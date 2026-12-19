"""Crawl public Czech school-canteen menus from strava.cz.

One row is one published dish. Phone numbers, emails and street addresses
are not stored. A dish is kept only when that string is in the response.
"""

from __future__ import annotations

import json
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = DATA / "strava_dishes.jsonl"
SEEN = DATA / "strava_seen.txt"
LOG = DATA / "strava_log.txt"
WORKERS = 10
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Content-Type": "text/plain;charset=UTF-8",
    "Referer": "https://app.strava.cz/",
    "Accept": "application/json",
}
SCHOOL = ("škol", "skol", "zš", "mš", "gymn", "mateř", "základ", "zaklad", "střed", "stred", "soš")
lock = threading.Lock()
stats = {"rows": 0, "ok": 0, "fail": 0, "empty": 0}


def call(url: str, payload: dict) -> tuple[int, str]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="GET",
        headers=HEADERS,
    )
    try:
        with urllib.request.urlopen(req, timeout=35) as resp:
            return resp.status, resp.read(3_000_000).decode("utf-8", "replace")
    except Exception:
        return 0, ""


def schoolish(row: dict) -> bool:
    name = " ".join(row.get("v_nazev") or []).lower()
    if "demo" in name:
        return False
    return any(word in name for word in SCHOOL)


def iso_date(text: str) -> str:
    parts = text.strip().split(".")
    if len(parts) != 3:
        return ""
    day, month, year = parts
    if len(year) != 4 or not day.isdigit() or not month.isdigit():
        return ""
    return f"{year}-{int(month):02d}-{int(day):02d}"


def rows_from(body: str, canteen: dict, source_url: str) -> list[dict]:
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return []
    name = " ".join(canteen.get("v_nazev") or []).strip()
    city = " ".join(canteen.get("v_mesto") or []).strip()
    found = []
    for rows in data[0].values():
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            dish = (row.get("nazev") or "").strip()
            menu_date = iso_date(str(row.get("datum") or ""))
            if len(dish) < 2 or not menu_date or dish not in body:
                continue
            found.append(
                {
                    "country": "Czech Republic",
                    "place": city,
                    "province": "",
                    "school": name,
                    "menu_date": menu_date,
                    "meal": (row.get("druh_popis") or row.get("druh_chod") or "lunch").strip(),
                    "dish": dish,
                    "quote": dish,
                    "source_url": source_url,
                    "provider": "strava.cz",
                }
            )
    return found


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    status, raw = call("https://app.strava.cz/api/zarAMesta", {"lang": "CZ"})
    if status != 200:
        raise SystemExit(f"directory {status}")
    directory = [row for row in json.loads(raw) if schoolish(row)]
    seen = set()
    if SEEN.exists():
        seen = {line.strip() for line in SEEN.read_text(encoding="utf-8").splitlines() if line.strip()}
    jobs = []
    for row in directory:
        cislo = (row.get("zarizeni") or [""])[0]
        if cislo and cislo not in seen:
            jobs.append((cislo, row))
    print(f"canteens {len(directory)} todo {len(jobs)}", flush=True)
    log = LOG.open("a", encoding="utf-8")
    log.write(f"canteens {len(directory)} todo {len(jobs)}\n")
    log.flush()
    out = OUT.open("a", encoding="utf-8")
    seen_fh = SEEN.open("a", encoding="utf-8")

    def work(job: tuple) -> None:
        cislo, canteen = job
        info_status, info_body = 0, ""
        for _ in range(2):
            info_status, info_body = call(
                "https://app.strava.cz/api/s4Polozky",
                {"cislo": cislo, "lang": "CZ", "polozky": "URLWSDL_S-URL"},
            )
            if info_status == 200 and info_body:
                break
        s5 = ""
        if info_status == 200 and info_body:
            try:
                info = json.loads(info_body)
                urls = info.get("urlwsdl_s") or []
                s5 = urls[0] if urls else ""
            except json.JSONDecodeError:
                s5 = ""
        menu_status, body = 0, ""
        for _ in range(2):
            menu_status, body = call(
                "https://app.strava.cz/api/jidelnicky",
                {"cislo": cislo, "s5url": s5, "lang": "CZ", "ignoreCert": False},
            )
            if menu_status == 200 and body:
                break
        source = f"https://app.strava.cz/api/jidelnicky?cislo={cislo}"
        items = rows_from(body, canteen, source) if menu_status == 200 and body else []
        with lock:
            if menu_status == 200 and body:
                for item in items:
                    out.write(json.dumps(item, ensure_ascii=False) + "\n")
                stats["rows"] += len(items)
                stats["ok"] += 1
                if not items:
                    stats["empty"] += 1
                seen_fh.write(cislo + "\n")
                if stats["ok"] % 50 == 0:
                    out.flush()
                    seen_fh.flush()
                    line = f"ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']}"
                    print(line, flush=True)
                    log.write(line + "\n")
                    log.flush()
            else:
                stats["fail"] += 1

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(work, job) for job in jobs]
        for future in as_completed(futures):
            future.result()
    out.flush()
    line = f"done ok {stats['ok']} rows {stats['rows']} empty {stats['empty']} fail {stats['fail']}"
    print(line, flush=True)
    log.write(line + "\n")
    log.close()


if __name__ == "__main__":
    main()
