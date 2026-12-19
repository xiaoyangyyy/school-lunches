"""Crawl public Skolmaten menus. One row is one dish on one day.

The client token is the one the public website bundle sends. A dish is kept
only when that exact string occurs in the response body.
"""

from __future__ import annotations

import json
import re
import ssl
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SCHOOLS_PATH = DATA / "skolmaten_schools.json"
OUT_PATH = DATA / "dishes.jsonl"
SEEN_PATH = DATA / "skolmaten_seen.txt"
LOG_PATH = DATA / "skolmaten_log.txt"
JS_URL = "https://skolmaten.se/assets/index-b5b6153b.js"
CTX = ssl.create_default_context()
WORKERS = 12
# Recent school weeks, including the week of 14 December 2026.
WEEKS_2026 = [(2026, week) for week in range(45, 52)]

lock = threading.Lock()
stats = {"rows": 0, "ok": 0, "empty": 0, "fail": 0, "skip_quote": 0}


def token() -> str:
    req = urllib.request.Request(JS_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
        text = resp.read().decode("utf-8", "replace")
    found = re.search(r"web-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text)
    if not found:
        raise SystemExit("no public client token in the site bundle")
    return found.group(0)


def get(url: str, token_value: str) -> tuple[int, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
            "client-token": token_value,
            "Referer": "https://skolmaten.se/",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
            return resp.status, resp.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception:
        return 0, ""


def list_schools(token_value: str) -> list[dict]:
    if SCHOOLS_PATH.exists() and SCHOOLS_PATH.stat().st_size > 1000:
        return json.loads(SCHOOLS_PATH.read_text(encoding="utf-8"))
    provinces = json.loads(get("https://skolmaten.se/api/4/provinces/", token_value)[1])
    schools = []
    for province in provinces.get("provinces") or []:
        status, raw = get(
            "https://skolmaten.se/api/4/districts/?province=" + province["id"],
            token_value,
        )
        if status != 200 or not raw:
            continue
        districts = json.loads(raw)
        print(f"province {province.get('name')} schools {len(schools)}", flush=True)
        for district in districts.get("districts") or []:
            status, raw = get(
                "https://skolmaten.se/api/4/schools/?district=" + district["id"],
                token_value,
            )
            if status != 200 or not raw:
                continue
            payload = json.loads(raw)
            for school in payload.get("schools") or []:
                schools.append(
                    {
                        "id": school.get("id"),
                        "name": school.get("name"),
                        "district": district.get("name"),
                        "province": province.get("name"),
                    }
                )
    SCHOOLS_PATH.write_text(json.dumps(schools, ensure_ascii=False), encoding="utf-8")
    return schools


def rows_from(body: str, school: dict, year: int, week: int) -> list[dict]:
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return []
    days = ((data.get("WeekState") or {}).get("Days") or [])
    found = []
    url = f"https://skolmaten.se/api/4/menu/{school['id']}?year={year}&week={week}"
    for day in days:
        date = (day.get("date") or "")[:10]
        if not date:
            continue
        for meal in day.get("Meals") or []:
            dish = (meal.get("name") or "").strip()
            if len(dish) < 2:
                continue
            if dish not in body:
                continue
            found.append(
                {
                    "country": "Sweden",
                    "place": school.get("district") or "",
                    "province": school.get("province") or "",
                    "school": school.get("name") or "",
                    "menu_date": date,
                    "meal": "lunch",
                    "dish": dish,
                    "quote": dish,
                    "source_url": url,
                    "provider": "skolmaten.se",
                }
            )
    return found


def load_seen() -> set[str]:
    if not SEEN_PATH.exists():
        return set()
    return {line.strip() for line in SEEN_PATH.read_text(encoding="utf-8").splitlines() if line.strip()}


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    token_value = token()
    schools = list_schools(token_value)
    log = LOG_PATH.open("a", encoding="utf-8")
    log.write(f"schools {len(schools)}\n")
    log.flush()
    print(f"schools {len(schools)}", flush=True)
    seen = load_seen()
    jobs = []
    for school in schools:
        if not school.get("id"):
            continue
        for year, week in WEEKS_2026:
            key = f"{school['id']}|{year}|{week}"
            if key not in seen:
                jobs.append((school, year, week, key))
    print(f"jobs {len(jobs)}", flush=True)
    log.write(f"jobs {len(jobs)}\n")
    log.flush()
    out = OUT_PATH.open("a", encoding="utf-8")
    seen_fh = SEEN_PATH.open("a", encoding="utf-8")

    def work(job: tuple) -> int:
        school, year, week, key = job
        url = f"https://skolmaten.se/api/4/menu/{school['id']}?year={year}&week={week}"
        status, body = 0, ""
        for _ in range(3):
            status, body = get(url, token_value)
            if status == 200 and body:
                break
        if status != 200 or not body:
            with lock:
                stats["fail"] += 1
            return 0
        items = rows_from(body, school, year, week)
        with lock:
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
                line = f"ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']} skip {stats['skip_quote']}"
                print(line, flush=True)
                log.write(line + "\n")
                log.flush()
        return len(items)

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(work, job) for job in jobs]
        for future in as_completed(futures):
            future.result()
    out.flush()
    seen_fh.flush()
    line = f"done ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']}"
    print(line, flush=True)
    log.write(line + "\n")
    log.close()


if __name__ == "__main__":
    main()
