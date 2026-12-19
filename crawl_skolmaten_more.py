"""Fetch earlier 2026 weeks for Swedish schools that already published a dish."""

from __future__ import annotations

import json
import re
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SPILL = Path(r"E:\school-lunches-data")
OUT = SPILL / "dishes_more.jsonl"
SEEN = SPILL / "skolmaten_more_seen.txt"
JS_URL = "https://skolmaten.se/assets/index-b5b6153b.js"
WEEKS = [(2026, week) for week in list(range(2, 25)) + list(range(33, 45))]
WORKERS = 48
lock = threading.Lock()
local = threading.local()
stats = {"rows": 0, "ok": 0, "empty": 0, "fail": 0}


def token() -> str:
    req = urllib.request.Request(JS_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as resp:
        text = resp.read().decode("utf-8", "replace")
    found = re.search(r"web-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text)
    if not found:
        raise SystemExit("no token")
    return found.group(0)


def schools() -> list[dict]:
    found = {}
    with (DATA / "dishes.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            url = row.get("source_url") or ""
            match = re.search(r"/menu/([^?]+)", url)
            if not match:
                continue
            sid = match.group(1)
            found[sid] = {
                "id": sid,
                "name": row.get("school") or "",
                "district": row.get("place") or "",
                "province": row.get("province") or "",
            }
    return list(found.values())


def session(token_value: str) -> requests.Session:
    current = getattr(local, "session", None)
    if current is None:
        current = requests.Session()
        current.headers.update(
            {
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
                "client-token": token_value,
                "Referer": "https://skolmaten.se/",
            }
        )
        local.session = current
    return current


def get(url: str, token_value: str) -> tuple[int, str]:
    try:
        resp = session(token_value).get(url, timeout=(5, 20))
    except Exception:
        return 0, ""
    if resp.status_code != 200:
        return resp.status_code, ""
    return 200, resp.text


def main() -> None:
    SPILL.mkdir(parents=True, exist_ok=True)
    token_value = token()
    units = schools()
    seen = set()
    if SEEN.exists():
        seen = {line.strip() for line in SEEN.read_text(encoding="utf-8").splitlines() if line.strip()}
    jobs = []
    for school in units:
        for year, week in WEEKS:
            key = f"{school['id']}|{year}|{week}"
            if key not in seen:
                jobs.append((school, year, week, key))
    print(f"schools {len(units)} jobs {len(jobs)}", flush=True)
    out = OUT.open("a", encoding="utf-8")
    seen_fh = SEEN.open("a", encoding="utf-8")

    def work(job: tuple) -> None:
        school, year, week, key = job
        url = f"https://skolmaten.se/api/4/menu/{school['id']}?year={year}&week={week}"
        status, body = 0, ""
        for _ in range(2):
            status, body = get(url, token_value)
            if status == 200 and body:
                break
        items = []
        if status == 200 and body:
            try:
                data = json.loads(body)
            except json.JSONDecodeError:
                data = {}
            for day in ((data.get("WeekState") or {}).get("Days") or []):
                date = (day.get("date") or "")[:10]
                for meal in day.get("Meals") or []:
                    dish = (meal.get("name") or "").strip()
                    if len(dish) < 2 or not date or dish not in body:
                        continue
                    items.append(
                        {
                            "country": "Sweden",
                            "place": school["district"],
                            "province": school["province"],
                            "school": school["name"],
                            "menu_date": date,
                            "meal": "lunch",
                            "dish": dish,
                            "quote": dish,
                            "source_url": url,
                            "provider": "skolmaten.se",
                        }
                    )
        with lock:
            if status == 200 and body:
                for item in items:
                    out.write(json.dumps(item, ensure_ascii=False) + "\n")
                stats["rows"] += len(items)
                stats["ok"] += 1
                if not items:
                    stats["empty"] += 1
                seen_fh.write(key + "\n")
                if stats["ok"] % 200 == 0:
                    out.flush()
                    seen_fh.flush()
                    print(f"ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']}", flush=True)
            else:
                stats["fail"] += 1

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(work, jobs, chunksize=4))
    out.flush()
    print(f"done ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']}", flush=True)


if __name__ == "__main__":
    main()
