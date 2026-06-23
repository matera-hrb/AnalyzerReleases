import requests
import os

token = os.getenv("GITHUB_TOKEN")
print(f"Token presente: {bool(token)}")

headers = {
    "Authorization": f"token {token}",
    "Accept": "application/vnd.github.v3+json"
}

repos = ["matera-spi/spi-main", "matera-spi/spi-dispute", "matera-spi/spi-messaging"]

for repo in repos:
    # Testa releases
    url_releases = f"https://api.github.com/repos/{repo}/releases/latest"
    r = requests.get(url_releases, headers=headers)
    print(f"\n{repo}")
    print(f"  /releases/latest -> Status {r.status_code}: {r.text[:200]}")

    # Testa tags como alternativa
    url_tags = f"https://api.github.com/repos/{repo}/tags"
    r2 = requests.get(url_tags, headers=headers)
    print(f"  /tags            -> Status {r2.status_code}: {r2.text[:200]}")
