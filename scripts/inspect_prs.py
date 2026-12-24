import json, sys
from collections import Counter

with open(f"data/raw/{sys.argv[1]}/issues.json", encoding="utf-8") as f:
    items = json.load(f)

merged = [i for i in items if i.get("pull_request", {}).get("merged_at")]

print("Birleşen PR:", len(merged))
print("En çok açanlar:", Counter(i["user"]["login"] for i in merged).most_common(5))
for i in merged[:10]:
    print(i["created_at"][:16], "->", i["pull_request"]["merged_at"][:16],
          i["user"]["login"], "|", i["title"][:60])