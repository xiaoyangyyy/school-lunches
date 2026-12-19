"""Crawl Occitanie lycée menus one school at a time, plus three smaller city files.

The catalog rejects offsets past 10,000, and each school stays under that.
Each dish must appear in the fetched page. Output goes to drive E.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

OUT = Path(r"E:\school-lunches-data\france_more.jsonl")
WORKERS = 8
lock = threading.Lock()
local = threading.local()
LYCEES = [
    (
        "Occitanie",
        "https://data.laregion.fr/api/explore/v2.1/catalog/datasets/menus-occitanie-easilys-annee-scolaire-2025-2026/records",
    ),
    (
        "Occitanie",
        "https://data.laregion.fr/api/explore/v2.1/catalog/datasets/menu-easylis-2024-2025/records",
    ),
]
CITIES = [
    (
        "Riedisheim",
        "https://data.mulhouse-alsace.fr/api/explore/v2.1/catalog/datasets/68271_menus-des-cantines-scolaires-de-riedisheim/records",
    ),
    (
        "Nantes",
        "https://data.nantesmetropole.fr/api/explore/v2.1/catalog/datasets/244400404_menus-cantines-scolaires-nantes-metropole/records",
    ),
    (
        "Orvault",
        "https://data.nantesmetropole.fr/api/explore/v2.1/catalog/datasets/214401143_menus-cantines-scolaires-orvault/records",
    ),
]


def session() -> requests.Session:
    current = getattr(local, "session", None)
    if current is None:
        current = requests.Session()
        current.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        local.session = current
    return current


def dishes(record: dict) -> list[tuple[str, str, str]]:
    if record.get("nom_de_l_etablissement"):
        dish = str(record.get("plat") or "").strip()
        if len(dish) < 2:
            return []
        meal = str(record.get("type_de_repas") or record.get("type_de_plat") or "lunch").strip()
        return [(str(record.get("nom_de_l_etablissement")).strip(), meal, dish)]
    school = str(record.get("commune") or record.get("ville") or "").strip()
    meal = str(record.get("type_menu") or "lunch").strip()
    found = []
    for field in ("entree", "plat", "dessert", "repas"):
        dish = str(record.get(field) or "").strip()
        if len(dish) >= 2:
            found.append((school, field if field != "repas" else meal, dish))
    return found


def rows_from(place: str, url: str, body: str, records: list[dict], offset: int, where: str) -> list[dict]:
    source = f"{url}?limit=100&offset={offset}"
    if where:
        source += "&where=" + requests.utils.quote(where)
    rows = []
    for record in records:
        menu_date = str(record.get("date") or "")[:10]
        if not menu_date:
            continue
        for school, meal, dish in dishes(record):
            if dish not in body:
                continue
            rows.append(
                {
                    "country": "France",
                    "place": record.get("commune") or record.get("ville") or place,
                    "province": place,
                    "school": school or place,
                    "menu_date": menu_date,
                    "meal": meal,
                    "dish": dish,
                    "quote": dish,
                    "source_url": source,
                    "provider": "opendatasoft",
                }
            )
    return rows


def schools(url: str) -> list[str]:
    resp = session().get(
        url,
        params={
            "select": "nom_de_l_etablissement",
            "group_by": "nom_de_l_etablissement",
            "limit": 100,
        },
        timeout=40,
    )
    resp.raise_for_status()
    return [row.get("nom_de_l_etablissement") or "" for row in resp.json().get("results") or [] if row.get("nom_de_l_etablissement")]


def pages_for(place: str, url: str, where: str) -> list[dict]:
    found = []
    offset = 0
    while offset <= 9900:
        resp = session().get(url, params={"limit": 100, "offset": offset, "where": where}, timeout=40)
        resp.raise_for_status()
        records = resp.json().get("results") or []
        if not records:
            break
        found.extend(rows_from(place, url, resp.text, records, offset, where))
        if len(records) < 100:
            break
        offset += 100
    return found


def city_pages(place: str, url: str) -> list[dict]:
    found = []
    offset = 0
    while True:
        resp = session().get(url, params={"limit": 100, "offset": offset}, timeout=40)
        resp.raise_for_status()
        records = resp.json().get("results") or []
        if not records:
            break
        found.extend(rows_from(place, url, resp.text, records, offset, ""))
        if len(records) < 100:
            break
        offset += 100
    return found


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    jobs = []
    for place, url in LYCEES:
        for name in schools(url):
            where = 'nom_de_l_etablissement = "' + name.replace('"', '""') + '"'
            jobs.append((place, url, where))
    print("school jobs", len(jobs), flush=True)
    total = 0
    with OUT.open("w", encoding="utf-8") as fh:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for index, rows in enumerate(pool.map(lambda job: pages_for(*job), jobs), start=1):
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                total += len(rows)
                if index % 5 == 0:
                    fh.flush()
                    print("schools", index, "rows", total, flush=True)
        for place, url in CITIES:
            rows = city_pages(place, url)
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            total += len(rows)
            print(place, "rows", len(rows), "total", total, flush=True)
            fh.flush()
    print("done", total, flush=True)


if __name__ == "__main__":
    main()
