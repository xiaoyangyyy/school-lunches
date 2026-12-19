"""Count the Japanese menu file before it is merged."""

import json
from collections import Counter
from pathlib import Path

places = Counter()
schools = set()
dates = []
n = 0
path = Path(r"E:\school-lunches-data\japan.jsonl")
with path.open(encoding="utf-8") as fh:
    for line in fh:
        row = json.loads(line)
        n += 1
        places[row.get("place") or ""] += 1
        schools.add(row.get("school") or "")
        if row.get("menu_date"):
            dates.append(row["menu_date"])
print("rows", n)
print("schools", len(schools))
print("places", len(places))
print("dates", min(dates), max(dates))
for place, count in places.most_common(20):
    print(f"{count}\t{place}")
