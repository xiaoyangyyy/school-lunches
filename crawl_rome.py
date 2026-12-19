"""Join Rome's published school-menu calendar with the dish tables.

A dish is kept only when that menu file states it, and a date is kept only
when the calendar assigns that menu code to that weekday. Output goes to drive E.
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
from pathlib import Path

OUT = Path(r"E:\school-lunches-data\italy.jsonl")
UA = {"User-Agent": "Mozilla/5.0", "Accept": "text/csv"}
FILES = [
    (
        "calendar",
        "2025-2026",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/de408480-acc0-4849-b03f-3e797280545d/download/calendario-codifica-2025-2026.csv",
    ),
    (
        "calendar",
        "2023-2024",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/820d7240-58e0-4450-b80c-22821d03e8e5/download/calendario-2023_2024.csv",
    ),
    (
        "estivo",
        "Infanzia",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/1a9fce57-61c6-4c2a-b4eb-e1c81b4cc665/download/menu-estivo-2021_2026-sez-infanzia.csv",
    ),
    (
        "estivo",
        "Ponte",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/053f0a2d-1e37-4c66-86b6-9ed0e13d2418/download/menu-estivo-2021_2026-sez-ponte.csv",
    ),
    (
        "estivo",
        "Primaria e secondaria",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/de993cca-21d2-4e3d-957b-378ad6f6c1fa/download/menu-estivo-2021_2026-sez-primaria-secondaria.csv",
    ),
    (
        "invernale",
        "Ponte",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/05dd9805-bd1d-4f2c-aa6c-44080393f7b2/download/menu-invernale-2021_2026-sez-ponte-1.csv",
    ),
    (
        "invernale",
        "Primaria e secondaria",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/0e3ab788-3723-4e75-8a06-b381c471db16/download/menu-invernale-2021_2026-sez-primaria-secondaria.csv",
    ),
    (
        "invernale",
        "Infanzia",
        "https://dati.comune.roma.it/catalog/it/dataset/f5465a97-0933-4710-ace9-cb6f9ec499fb/resource/c129b084-b205-45b2-b536-8106428f75c5/download/menu-invernale-2021_2026-sez-infanzia.csv",
    ),
]


def get(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read()
    text = raw.decode("latin-1").replace("\r\n", "\n").replace("\r", "\n")
    return text


def day_name(value: str) -> str:
    text = value.strip().lower().replace(" ", "")
    for src, dst in (("à", "a"), ("è", "e"), ("é", "e"), ("ì", "i"), ("ò", "o"), ("ù", "u")):
        text = text.replace(src, dst)
    return text


def iso_date(value: str) -> str:
    parts = value.strip().split("/")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return ""
    day, month, year = parts
    return f"{year}-{int(month):02d}-{int(day):02d}"


def read_csv(body: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(body.lstrip("\ufeff")), delimiter=";")
    return list(reader)


def main() -> None:
    calendars = []
    menus: dict[tuple[str, str], tuple[str, str, dict[tuple[str, str], list[tuple[str, str]]]]] = {}
    for kind, label, url in FILES:
        body = get(url)
        rows = read_csv(body)
        print(kind, label, "lines", len(rows), flush=True)
        if kind == "calendar":
            calendars.append(rows)
            continue
        dishes: dict[tuple[str, str], list[tuple[str, str]]] = {}
        for row in rows:
            code = (row.get("Cod") or "").strip()
            weekday = day_name(row.get("Giorno") or "")
            meal = (row.get("Tipo Pasto") or "").strip()
            dish = " ".join((row.get("Portata") or "").split())
            if not code or not weekday or len(dish) < 2 or dish not in body:
                continue
            dishes.setdefault((code, weekday), []).append((meal, dish))
        menus[(kind, label)] = (url, body, dishes)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    with OUT.open("w", encoding="utf-8") as fh:
        for rows in calendars:
            for row in rows:
                menu_date = iso_date(row.get("Data") or "")
                season_text = (row.get("Tipo menu") or "").lower()
                season = "estivo" if "estivo" in season_text else "invernale" if "invernale" in season_text else ""
                code = (row.get("Cod") or "").strip()
                weekday = day_name(row.get("Giorno") or "")
                municipio = (row.get("Municipio") or "").strip()
                if not menu_date or not season or not code or not weekday:
                    continue
                place = f"Roma municipio {municipio}" if municipio else "Roma"
                for (menu_season, section), (url, _body, dishes) in menus.items():
                    if menu_season != season:
                        continue
                    for meal, dish in dishes.get((code, weekday), []):
                        fh.write(
                            json.dumps(
                                {
                                    "country": "Italy",
                                    "place": place,
                                    "province": "Lazio",
                                    "school": f"Roma {section}",
                                    "menu_date": menu_date,
                                    "meal": meal,
                                    "dish": dish,
                                    "quote": dish,
                                    "source_url": url,
                                    "provider": "dati.comune.roma.it",
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                        total += 1
    print("done", total, flush=True)


if __name__ == "__main__":
    main()
