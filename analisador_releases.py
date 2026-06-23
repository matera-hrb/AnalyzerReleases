import os
import json
import requests
import difflib
from datetime import datetime

# Configurações Iniciais
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")  # Execute: $env:GITHUB_TOKEN = "seu_token"
ARQUIVO_ESTADO = "estado_releases.json"
ARQUIVO_CONFIG = "contratos_config.json"
PASTA_RELATORIOS = "relatorios"
HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

# ---------------------------------------------------------------------------
# Persistência
# ---------------------------------------------------------------------------

def carregar_estado():
    if os.path.exists(ARQUIVO_ESTADO):
        with open(ARQUIVO_ESTADO, "r", encoding="utf-8") as f:
            conteudo = f.read().strip()
            if conteudo:
                return json.loads(conteudo)
    return {}

def salvar_estado(estado):
    with open(ARQUIVO_ESTADO, "w", encoding="utf-8") as f:
        json.dump(estado, f, indent=4)

def carregar_config():
    with open(ARQUIVO_CONFIG, "r", encoding="utf-8") as f:
        return json.load(f)

# ---------------------------------------------------------------------------
# GitHub API
# ---------------------------------------------------------------------------

def obter_ultima_release(repo):
    """Retorna o nome da tag mais recente do repositório."""
    url = f"https://api.github.com/repos/{repo}/tags"
    resposta = requests.get(url, headers=HEADERS)
    if resposta.status_code == 200:
        tags = resposta.json()
        return tags[0].get("name") if tags else None
    print(f"    ❌ HTTP {resposta.status_code}: {resposta.json().get('message', resposta.text)}")
    return None

def buscar_commits(repo, versao_antiga, versao_nova):
    """Retorna lista de títulos dos commits entre duas versões."""
    url = f"https://api.github.com/repos/{repo}/compare/{versao_antiga}...{versao_nova}"
    resposta = requests.get(url, headers=HEADERS)
    if resposta.status_code == 200:
        commits = resposta.json().get("commits", [])
        return [c["commit"]["message"].split("\n")[0] for c in commits]
    return []

def baixar_arquivo_contrato(repo, versao, caminho):
    """Baixa o conteúdo de um arquivo direto pelo raw do GitHub."""
    url = f"https://raw.githubusercontent.com/{repo}/{versao}/{caminho}"
    resposta = requests.get(url, headers=HEADERS)
    return resposta.text if resposta.status_code == 200 else None

# ---------------------------------------------------------------------------
# Diff de contratos
# ---------------------------------------------------------------------------

def gerar_diff(conteudo_antigo, conteudo_novo, caminho):
    """
    Compara duas versões de um arquivo e retorna o diff e o status.
    Status possíveis: 'novo', 'removido', 'modificado', 'sem_mudancas', 'nao_encontrado'
    """
    if conteudo_antigo is None and conteudo_novo is None:
        return None, "nao_encontrado"
    if conteudo_antigo is None:
        return "Arquivo não existia na versão anterior.", "novo"
    if conteudo_novo is None:
        return "Arquivo não encontrado na nova versão.", "removido"

    linhas_antigas = conteudo_antigo.splitlines(keepends=True)
    linhas_novas = conteudo_novo.splitlines(keepends=True)

    diff = list(difflib.unified_diff(
        linhas_antigas,
        linhas_novas,
        fromfile=f"{caminho} (anterior)",
        tofile=f"{caminho} (nova)",
        lineterm=""
    ))

    if not diff:
        return None, "sem_mudancas"

    return "\n".join(diff), "modificado"

# ---------------------------------------------------------------------------
# Geração do relatório Markdown
# ---------------------------------------------------------------------------

ICONES_STATUS = {
    "novo":          "🆕 Novo",
    "removido":      "❌ Removido",
    "modificado":    "📝 Modificado",
    "sem_mudancas":  "✅ Sem mudanças",
    "nao_encontrado": "⚠️ Não encontrado",
}

def gerar_relatorio(resultados, data_execucao):
    os.makedirs(PASTA_RELATORIOS, exist_ok=True)
    nome_arquivo = os.path.join(
        PASTA_RELATORIOS,
        f"relatorio_{data_execucao.strftime('%Y-%m-%d_%H-%M-%S')}.md"
    )

    linhas = []
    linhas.append("# Relatório de Releases")
    linhas.append(f"\n**Gerado em:** {data_execucao.strftime('%d/%m/%Y às %H:%M:%S')}\n")
    linhas.append("---\n")

    repos_com_mudanca = [r for r in resultados if r.get("tem_mudanca")]

    # --- Resumo executivo ---
    linhas.append("## Resumo\n")
    for r in resultados:
        if r.get("tem_mudanca"):
            linhas.append(f"- 🚀 **{r['nome_display']}**: `{r['versao_antiga']}` → `{r['versao_nova']}`")
        else:
            versao = r.get("versao_nova") or "desconhecida"
            linhas.append(f"- ✅ **{r['nome_display']}**: sem novidades (`{versao}`)")

    if not repos_com_mudanca:
        linhas.append("\n> Nenhuma nova release detectada em todos os repositórios.\n")
        with open(nome_arquivo, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas))
        return nome_arquivo

    linhas.append("\n---\n")

    # --- Detalhes por repositório ---
    for r in repos_com_mudanca:
        linhas.append(f"## {r['nome_display']}")
        linhas.append(f"\n**Release:** `{r['versao_antiga']}` → `{r['versao_nova']}`\n")

        # Commits
        commits = r.get("commits", [])
        if commits:
            linhas.append("### Commits\n")
            for msg in commits:
                linhas.append(f"- {msg}")
            linhas.append("")

        # Contratos alterados
        contratos = r.get("contratos", {})
        if contratos:
            linhas.append("### Alterações em Contratos\n")
            for tipo_descricao, arquivos in contratos.items():
                linhas.append(f"#### {tipo_descricao}\n")
                for arq in arquivos:
                    caminho = arq["caminho"]
                    status = arq["status"]
                    diff = arq["diff"]
                    label = ICONES_STATUS.get(status, status)

                    linhas.append(f"**{label}** — `{caminho}`\n")

                    if status == "modificado" and diff:
                        linhas.append("```diff")
                        linhas.append(diff)
                        linhas.append("```\n")
                    elif diff:
                        linhas.append(f"> {diff}\n")

        linhas.append("---\n")

    with open(nome_arquivo, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))

    return nome_arquivo

# ---------------------------------------------------------------------------
# Fluxo principal
# ---------------------------------------------------------------------------

def iniciar_varredura():
    print("Iniciando varredura de repositórios...")
    config = carregar_config()
    estado_atual = carregar_estado()
    repositorios_config = config.get("repositorios", {})

    resultados = []
    data_execucao = datetime.now()

    for repo, dados_repo in repositorios_config.items():
        nome_display = dados_repo.get("nome_display", repo)
        print(f"  Analisando {nome_display}...")

        ultima_versao_github = obter_ultima_release(repo)

        if not ultima_versao_github:
            print(f"    ⚠️ Não foi possível obter a release de {nome_display}.")
            continue

        versao_conhecida = estado_atual.get(repo)

        if ultima_versao_github == versao_conhecida:
            resultados.append({
                "repo": repo,
                "nome_display": nome_display,
                "tem_mudanca": False,
                "versao_nova": ultima_versao_github,
            })
            continue

        print(f"    🚀 Nova release: {versao_conhecida} → {ultima_versao_github}")

        resultado = {
            "repo": repo,
            "nome_display": nome_display,
            "tem_mudanca": True,
            "versao_antiga": versao_conhecida,
            "versao_nova": ultima_versao_github,
            "commits": [],
            "contratos": {},
        }

        # Commits entre versões
        if versao_conhecida:
            resultado["commits"] = buscar_commits(repo, versao_conhecida, ultima_versao_github)

        # Diff de cada contrato mapeado
        for tipo_chave, tipo_dados in dados_repo.get("contratos", {}).items():
            descricao = tipo_dados.get("descricao", tipo_chave)
            caminhos = tipo_dados.get("caminhos", [])

            if not caminhos:
                continue

            arquivos_diff = []
            for caminho in caminhos:
                conteudo_antigo = (
                    baixar_arquivo_contrato(repo, versao_conhecida, caminho)
                    if versao_conhecida else None
                )
                conteudo_novo = baixar_arquivo_contrato(repo, ultima_versao_github, caminho)
                diff, status = gerar_diff(conteudo_antigo, conteudo_novo, caminho)
                arquivos_diff.append({"caminho": caminho, "status": status, "diff": diff})

            # Inclui o tipo no relatório apenas se houver algo além de "sem_mudancas"
            if any(a["status"] != "sem_mudancas" for a in arquivos_diff):
                resultado["contratos"][descricao] = arquivos_diff

        estado_atual[repo] = ultima_versao_github
        salvar_estado(estado_atual)
        resultados.append(resultado)

    arquivo_relatorio = gerar_relatorio(resultados, data_execucao)
    print(f"\n✅ Relatório gerado: {arquivo_relatorio}")


if __name__ == "__main__":
    # Para rodar continuamente: envolva iniciar_varredura() em um loop com time.sleep(300)
    # ou agende via Cron (Linux) / Agendador de Tarefas (Windows).
    iniciar_varredura()