"""Crawl published Matilda menus for Norwegian municipal kitchens and Finnish schools.

Each dish must appear in the response. Output goes to drive E.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

OUT = Path(r"E:\school-lunches-data\matilda.jsonl")
WORKERS = 6
COUNTRY = {"NO": "Norway", "FI": "Finland", "SE": "Sweden", "DK": "Denmark", "IS": "Iceland"}
KEEP = ("koulu", "päiväkoti", "paivakoti", "lukio", "kommune", "barnehage", "barneskole", "ungdomsskole")
lock = threading.Lock()
local = threading.local()


def session() -> requests.Session:
    current = getattr(local, "session", None)
    if current is None:
        current = requests.Session()
        current.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        local.session = current
    return current


def wanted(name: str) -> bool:
    low = name.lower()
    if any(marker in low for marker in KEEP):
        return True
    return "skole" in low and "skola" not in low and "för" not in low


def rows_for(item: dict) -> list[dict]:
    url = (
        "https://menu.matildaplatform.com/api/menu?distributorId="
        + item["id"]
        + "&startDate=2026-08-01&endDate=2026-12-18&lang=sv"
    )
    resp = session().get(url, timeout=40)
    if resp.status_code != 200:
        return []
    body = resp.text
    data = resp.json()
    distributor = data.get("distributor") or {}
    address = distributor.get("address") or {}
    country = COUNTRY.get(address.get("addressCountry") or "", address.get("addressCountry") or "")
    school = distributor.get("name") or item.get("name") or ""
    found = []
    for meal in data.get("meals") or []:
        menu_date = str(meal.get("date") or "")[:10]
        meal_name = (meal.get("name") or "lunch").strip() or "lunch"
        if not menu_date:
            continue
        for course in meal.get("courses") or []:
            dish = " ".join(str(course.get("name") or "").split())
            if len(dish) < 2 or dish not in body:
                continue
            found.append(
                {
                    "country": country,
                    "place": address.get("addressLocality") or "",
                    "province": "",
                    "school": school,
                    "menu_date": menu_date,
                    "meal": meal_name,
                    "dish": dish,
                    "quote": dish,
                    "source_url": url,
                    "provider": "matildaplatform.com",
                }
            )
    return found


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    listed = session().get("https://menu.matildaplatform.com/api/distributors", timeout=40)
    listed.raise_for_status()
    jobs = [row for row in listed.json()["distributors"] if wanted(row.get("name") or "")]
    print("kitchens", len(jobs), flush=True)
    total = 0
    with OUT.open("w", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for index, rows in enumerate(pool.map(rows_for, jobs), start=1):
            with lock:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                total += len(rows)
                if index % 5 == 0 or index == len(jobs):
                    fh.flush()
                    print("kitchens", index, "rows", total, flush=True)
    print("done", total, flush=True)


if __name__ == "__main__":
    main()
