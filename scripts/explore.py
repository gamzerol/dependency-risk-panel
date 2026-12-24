import json, os, re, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

from statistics import median


load_dotenv()
GH = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}
PACKAGE = sys.argv[1] if len(sys.argv) > 1 else "axios"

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


r = requests.get(f"https://registry.npmjs.org/{PACKAGE}", timeout=30)
r.raise_for_status()
npm = r.json()
save_raw("npm", npm)
latest = npm["dist-tags"]["latest"]
def parse_repo(value):
    url = value.get("url", "") if isinstance(value, dict) else (value or "")
    match = re.search(r"github(?:\.com)?[/:]([^/]+)/([^/#?]+)", url)
    if not match and ":" not in url and url.count("/") == 1:
        match = re.search(r"^([^/]+)/([^/]+)$", url)
    if not match:
        sys.exit(f"GitHub adresi okunamadı: {value!r}")
    return match.group(1), match.group(2).removesuffix(".git")

owner, repo = parse_repo(npm.get("repository"))
r = requests.get(f"https://api.github.com/repos/{owner}/{repo}",
                 headers=GH, timeout=30)
r.raise_for_status()
repo_info = r.json()
save_raw("repo", repo_info)

print("Arşivlenmiş:", "evet" if repo_info["archived"] else "hayır")

since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
commits = get_all(f"https://api.github.com/repos/{owner}/{repo}/commits",
                  {"since": since, "per_page": 100})
save_raw("commits", commits)


authors = {}
for c in commits:
    user = c["author"]  
    name = user["login"] if user else c["commit"]["author"]["email"]
    if (user and user["type"] == "Bot") or name.endswith("[bot]"):
        continue
    authors[name] = authors.get(name, 0) + 1

total = sum(authors.values())
age = datetime.now(timezone.utc) - datetime.fromisoformat(
    npm["time"][latest].replace("Z", "+00:00"))

print("Repo:", f"{owner}/{repo}")
print("Son sürüm:", latest, npm["time"][latest])
print("Son sürümden bu yana:", age.days, "gün")
print("npm deprecated:", "evet" if npm["versions"][latest].get("deprecated") else "hayır")
print("Aktif katkıcı:", len(authors))
print("En aktif katkıcının payı:", f"{max(authors.values()) / total:.0%}" if total else "-")

WINDOW = timedelta(days=90)
now = datetime.now(timezone.utc)
start, end = now - 2 * WINDOW, now - WINDOW

def parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))

items = get_all(f"https://api.github.com/repos/{owner}/{repo}/issues",
                {"state": "all", "since": start.isoformat(), "per_page": 100})
save_raw("issues", items)

cohort = [i for i in items
          if start <= parse(i["created_at"]) < end and i["user"]["type"] != "Bot"]
issues = [i for i in cohort if "pull_request" not in i]
prs = [i for i in cohort if "pull_request" in i]

def report(label, rows, done_at):
    days = []
    for row in rows:
        done = done_at(row)
        if done:
            duration = parse(done) - parse(row["created_at"])
            if duration <= WINDOW:
                days.append(duration.total_seconds() / 86400)
    if len(rows) < 10:
        print(f"{label}: yetersiz veri ({len(rows)} kayıt)")
        return
    mid = f"{median(days):.1f} gün" if days else "-"
    print(f"{label}: {len(rows)} açıldı, 90 günde sonuçlanan "
          f"{len(days) / len(rows):.0%}, medyan süre {mid}")

report("Issue kapanma", issues, lambda i: i["closed_at"])
report("PR birleştirme", prs, lambda i: i["pull_request"].get("merged_at"))

TEAM = {"OWNER", "MEMBER", "COLLABORATOR"}
details = []
for p in prs:
    if p["pull_request"].get("merged_at"):
        r = requests.get(p["pull_request"]["url"], headers=GH, timeout=30)
        r.raise_for_status()
        details.append(r.json())
save_raw("merged_prs", details)

mergers = {d["merged_by"]["login"] for d in details if d["merged_by"]}
external = [i for i in prs
            if i["author_association"] not in TEAM
            and i["user"]["login"] not in mergers]

print("PR birleştirenler:", ", ".join(sorted(mergers)) or "-")
print("Hâlâ açık PR:", sum(i["state"] == "open" for i in prs))
report("PR birleştirme (dış katkı)", external,
       lambda i: i["pull_request"].get("merged_at"))