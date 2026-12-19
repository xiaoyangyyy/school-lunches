"""Crawl published French municipal school-canteen menus."""

from __future__ import annotations

import json
from pathlib import Path

import requests

OUT = Path(r"E:\school-lunches-data\france.jsonl")
SOURCES = [
    (
        "Rennes",
        "https://data.rennesmetropole.fr/api/explore/v2.1/catalog/datasets/menus-cantines/records",
        ["entree", "plat", "legumes", "laitage", "dessert", "gouter", "gouter_02"],
        "date",
        "secteur",
    ),
    (
        "Toulouse",
        "https://data.toulouse-metropole.fr/api/explore/v2.1/catalog/datasets/menus/records",
        ["libelle_plat"],
        "datemenu",
        "libelle_population_cible",
    ),
]


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    rows = 0
    with OUT.open("w", encoding="utf-8") as fh:
        for place, url, dish_fields, date_field, school_field in SOURCES:
            offset = 0
            while True:
                resp = session.get(url, params={"limit": 100, "offset": offset}, timeout=40)
                resp.raise_for_status()
                body = resp.text
                payload = resp.json()
                batch = payload.get("results") or []
                if not batch:
                    break
                for record in batch:
                    menu_date = str(record.get(date_field) or "")[:10]
                    school = str(record.get(school_field) or place)
                    for field in dish_fields:
                        dish = str(record.get(field) or "").strip()
                        if len(dish) < 2 or not menu_date or dish not in body:
                            continue
                        fh.write(
                            json.dumps(
                                {
                                    "country": "France",
                                    "place": place,
                                    "province": "",
                                    "school": f"{place} {school}",
                                    "menu_date": menu_date,
                                    "meal": field,
                                    "dish": dish,
                                    "quote": dish,
                                    "source_url": f"{url}?offset={offset}",
                                    "provider": "opendatasoft",
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                        rows += 1
                print(place, offset, "rows", rows, flush=True)
                offset += 100
                if len(batch) < 100:
                    break
    print("done", rows, flush=True)


if __name__ == "__main__":
    main()
