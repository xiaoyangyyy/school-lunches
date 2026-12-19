"""Combine crawled menus into one table and count coverage."""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SPILL = Path(r"E:\school-lunches-data")
OUT_JSONL = SPILL / "lunches.jsonl"
OUT_CSV = SPILL / "lunches.csv"
SOURCES = [
    DATA / "strava_dishes.jsonl",
    DATA / "jamix_dishes.jsonl",
    DATA / "dishes.jsonl",
    SPILL / "dishes_more.jsonl",
    DATA / "school_lunches.jsonl",
    SPILL / "openmensa.jsonl",
    SPILL / "france.jsonl",
    SPILL / "brazil.jsonl",
    SPILL / "italy.jsonl",
    SPILL / "matilda.jsonl",
    SPILL / "france_more.jsonl",
    SPILL / "japan.jsonl",
]
SK_NAME = ("školského", "základná", "materská", "zariadenie škol", "stredná odborn", "školská jedáleň")
SK_CITY = (
    "bratislava", "košice", "kosice", "žilina", "zilina", "prešov", "presov", "nitra",
    "banská", "banska", "trnava", "trenčín", "trencin", "poprad", "prievidza", "zvolen",
    "považská", "povazska", "nové zámky", "nove zamky", "michalovce", "komárno", "komarno",
    "levice", "bardejov", "liptovský", "liptovsky", "ružomberok", "ruzomberok", "piešťany",
    "piestany", "topoľčany", "topolcany", "dunajská", "dunajska", "trebišov", "trebisov",
    "čadca", "cadca", "lučenec", "lucenec", "handlová", "handlova", "malacky", "pezinok",
    "skalica", "senica", "galanta", "šala", "sala", "brezno", "detva", "rožňava", "roznava",
    "kežmarok", "kezmarok", "sabinov", "svidník", "svidnik", "vranov", "snina", "humenné",
    "humenne", "senec", "holíč", "holic", "myjava", "puchov", "púchov", "bytča", "bytca",
    "námestovo", "namestovo", "tvrdošín", "tvrdosin", "revúca", "revuca", "krupina",
    "žiar nad hronom", "ziar nad hronom", "žarnovica", "zarnovica", "nová dubnica",
    "dubnica", "povazska bystrica", "považská bystrica", "banská bystrica", "banska bystrica",
    "banská štiavnica", "banska stiavnica", "spišská", "spisska", "kremnica", "nová baňa",
    "stará ľubovňa", "stara lubovna", "medzilaborce", "svidnik", "geľnica", "gelnica",
)


def country_of(row: dict) -> str:
    if row.get("country") != "Czech Republic":
        return row.get("country") or ""
    name = (row.get("school") or "").lower()
    city = (row.get("place") or "").lower()
    if any(marker in name for marker in SK_NAME) or any(city.startswith(marker) or marker in city for marker in SK_CITY):
        return "Slovakia"
    return "Czech Republic"


def iter_rows():
    for path in SOURCES:
        if not path.exists():
            continue
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "authority" in row and "school" not in row:
                    row = {
                        "country": row.get("country") or "",
                        "place": row.get("place") or "",
                        "province": "",
                        "school": row.get("authority") or "",
                        "menu_date": row.get("menu_date") or "",
                        "meal": row.get("meal") or "",
                        "dish": row.get("dish") or "",
                        "quote": row.get("quote") or "",
                        "source_url": row.get("source_url") or "",
                        "provider": "official-page",
                    }
                row["country"] = country_of(row)
                yield row


def main() -> None:
    fields = ["country", "place", "province", "school", "menu_date", "meal", "dish", "quote", "source_url", "provider"]
    seen = set()
    countries = set()
    schools = set()
    count = 0
    with OUT_JSONL.open("w", encoding="utf-8") as jsonl, OUT_CSV.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in iter_rows():
            key = (
                row.get("country"),
                row.get("school"),
                row.get("menu_date"),
                row.get("meal"),
                row.get("dish"),
                row.get("source_url"),
            )
            if key in seen:
                continue
            seen.add(key)
            item = {field: row.get(field) or "" for field in fields}
            jsonl.write(json.dumps(item, ensure_ascii=False) + "\n")
            writer.writerow(item)
            count += 1
            countries.add(item["country"])
            schools.add((item["country"], item["school"]))
            if count % 50000 == 0:
                print(f"merged {count}", flush=True)
    print(f"rows {count} schools {len(schools)} countries {len(countries)}")
    print(sorted(countries))


if __name__ == "__main__":
    main()
