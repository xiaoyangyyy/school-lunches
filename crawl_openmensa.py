"""Crawl OpenMensa canteen lunches for Germany and neighbouring countries.

Each dish must appear in the response body. Output goes to drive E.
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

OUT = Path(r"E:\school-lunches-data\openmensa.jsonl")
SEEN = Path(r"E:\school-lunches-data\openmensa_seen.txt")
WORKERS = 8
lock = threading.Lock()
local = threading.local()
stats = {"rows": 0, "ok": 0, "empty": 0, "fail": 0}


def session() -> requests.Session:
    current = getattr(local, "session", None)
    if current is None:
        current = requests.Session()
        current.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        local.session = current
    return current


def get(url: str) -> tuple[int, str]:
    for attempt in range(6):
        try:
            resp = session().get(url, timeout=(5, 25))
        except Exception:
            time.sleep(1 + attempt)
            continue
        if resp.status_code == 429:
            time.sleep(2 + attempt * 2)
            continue
        if resp.status_code != 200:
            return resp.status_code, ""
        return 200, resp.text
    return 429, ""


def country_of(lat: float | None, lon: float | None) -> str:
    if lat is None or lon is None:
        return ""
    if 49.45 <= lat <= 50.18 and 5.73 <= lon <= 6.53:
        return "Luxembourg"
    if 45.82 <= lat <= 47.81 and 5.96 <= lon <= 10.49 and (lat < 47.55 or lon < 8.2):
        return "Switzerland"
    if 46.35 <= lat <= 49.02 and 9.53 <= lon <= 17.2 and not (lat >= 47.6 and lon <= 13.0 and lat >= 48.1):
        if lon >= 9.6 and not (lat > 48.7 and lon < 12.9):
            return "Austria"
    if 47.2 <= lat <= 55.1 and 5.8 <= lon <= 15.1:
        return "Germany"
    return ""


def canteens() -> list[dict]:
    found = []
    for page in range(1, 8):
        status, body = get(f"https://openmensa.org/api/v2/canteens?page={page}")
        if status != 200 or not body:
            break
        rows = json.loads(body)
        if not rows:
            break
        found.extend(rows)
        if len(rows) < 100:
            break
    return found


def rows_for(canteen: dict) -> list[dict]:
    cid = canteen["id"]
    coords = canteen.get("coordinates") or [None, None]
    country = country_of(coords[0], coords[1])
    status, body = get(f"https://openmensa.org/api/v2/canteens/{cid}/days?start=2026-12-01")
    if status != 200 or not body:
        return None
    try:
        days = json.loads(body)
    except json.JSONDecodeError:
        return []
    found = []
    for day in days:
        date = day.get("date") or ""
        if not date or day.get("closed"):
            continue
        meal_status, meal_body = get(f"https://openmensa.org/api/v2/canteens/{cid}/days/{date}/meals")
        if meal_status == 429 or meal_status == 0:
            return None
        if meal_status != 200 or not meal_body:
            continue
        try:
            meals = json.loads(meal_body)
        except json.JSONDecodeError:
            continue
        for meal in meals:
            dish = (meal.get("name") or "").strip()
            if len(dish) < 2 or dish not in meal_body:
                continue
            found.append(
                {
                    "country": country,
                    "place": canteen.get("city") or "",
                    "province": "",
                    "school": canteen.get("name") or "",
                    "menu_date": date,
                    "meal": (meal.get("category") or "lunch").strip(),
                    "dish": dish,
                    "quote": dish,
                    "source_url": f"https://openmensa.org/api/v2/canteens/{cid}/days/{date}/meals",
                    "provider": "openmensa.org",
                }
            )
    return found


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if SEEN.exists():
        seen = {line.strip() for line in SEEN.read_text(encoding="utf-8").splitlines() if line.strip()}
    jobs = [row for row in canteens() if str(row.get("id")) not in seen]
    print(f"canteens {len(jobs)}", flush=True)
    out = OUT.open("a", encoding="utf-8")
    seen_fh = SEEN.open("a", encoding="utf-8")

    def work(canteen: dict) -> None:
        try:
            items = rows_for(canteen)
        except Exception:
            items = None
        with lock:
            if items is not None:
                for item in items:
                    out.write(json.dumps(item, ensure_ascii=False) + "\n")
                stats["rows"] += len(items)
                stats["ok"] += 1
                if not items:
                    stats["empty"] += 1
                seen_fh.write(str(canteen["id"]) + "\n")
                if stats["ok"] % 25 == 0:
                    out.flush()
                    seen_fh.flush()
                    print(
                        f"ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']}",
                        flush=True,
                    )
            else:
                stats["fail"] += 1

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(work, jobs, chunksize=2))
    out.flush()
    seen_fh.flush()
    print(f"done ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']}", flush=True)


if __name__ == "__main__":
    main()
