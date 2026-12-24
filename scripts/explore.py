import json, os, re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()
GH = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}
PACKAGE = "axios"

def save_raw(name, data):
    path = Path("data/raw") / PACKAGE / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")

def get_all(url, params=None):
    items = []
    while url:
        r = requests.get(url, headers=GH, params=params, timeout=30)
        r.raise_for_status()
        items += r.json()
        url, params = r.links.get("next", {}).get("url"), None
    return items

# 1) npm: repo adresi ve son sürüm
r = requests.get(f"https://registry.npmjs.org/{PACKAGE}", timeout=30)
r.raise_for_status()
npm = r.json()
save_raw("npm", npm)
latest = npm["dist-tags"]["latest"]
owner, repo = re.search(r"github\.com[/:]([^/]+)/([^/#]+?)(?:\.git)?$",
                        npm["repository"]["url"]).groups()

# 2) GitHub: son 30 günün commit'leri
since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
commits = get_all(f"https://api.github.com/repos/{owner}/{repo}/commits",
                  {"since": since, "per_page": 100})
save_raw("commits", commits)

# 3) Botları ayıkla, katkıcıları say
authors = {}
for c in commits:
    user = c["author"]  # e-posta bir GitHub hesabına bağlı değilse None
    name = user["login"] if user else c["commit"]["author"]["email"]
    if (user and user["type"] == "Bot") or name.endswith("[bot]"):
        continue
    authors[name] = authors.get(name, 0) + 1

total = sum(authors.values())
print("Repo:", f"{owner}/{repo}")
print("Son sürüm:", latest, npm["time"][latest])
print("Aktif katkıcı:", len(authors))
print("En aktif katkıcının payı:", f"{max(authors.values()) / total:.0%}" if total else "-")