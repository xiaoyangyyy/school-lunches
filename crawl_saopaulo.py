"""Crawl São Paulo's published school-meal menus.

Each dish must appear in the file the city posted. Output goes to drive E.
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
from pathlib import Path

OUT = Path(r"E:\school-lunches-data\brazil.jsonl")
PACKAGE = (
    "https://dados.prefeitura.sp.gov.br/api/3/action/package_show"
    "?id=cardapios-da-alimentacao-escolar"
)
UA = {"User-Agent": "Mozilla/5.0", "Accept": "text/csv,application/json"}
SKIP_PREFIXES = ("nota:", "as refeicoes seguem", "as refeições seguem", "informativo")


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read()


def resources() -> list[tuple[str, str]]:
    data = json.loads(get(PACKAGE))
    found = []
    for item in data["result"]["resources"]:
        name = item.get("name") or ""
        fmt = (item.get("format") or "").lower()
        url = item.get("url") or ""
        lowered = name.lower()
        if "csv" not in fmt and not url.lower().endswith(".csv"):
            continue
        if "dicion" in lowered or "nota" in lowered:
            continue
        if "card" not in lowered and "publicac" not in url.lower():
            continue
        found.append((name, url))
    return found


def dishes(cell: str) -> list[str]:
    parts = []
    for chunk in cell.replace("\r", "\n").split("\n"):
        for piece in chunk.split(";"):
            dish = " ".join(piece.split()).strip(" -")
            if len(dish) < 2:
                continue
            if dish.lower().startswith(SKIP_PREFIXES):
                continue
            parts.append(dish)
    return parts


def rows_for(name: str, url: str, body: str) -> list[dict]:
    sample = body.lstrip("\ufeff")
    try:
        reader = csv.DictReader(io.StringIO(sample), delimiter=";")
    except csv.Error:
        return []
    if not reader.fieldnames:
        return []
    fields = {field.strip().upper(): field for field in reader.fieldnames if field}
    menu_key = fields.get("CARDAPIO") or fields.get("CARDÁPIO")
    date_key = fields.get("DATA")
    meal_key = fields.get("REFEICAO") or fields.get("REFEIÇÃO")
    unit_key = fields.get("UNIDADE")
    age_key = fields.get("IDADE")
    status_key = fields.get("STATUS")
    if not menu_key or not date_key:
        print("skip schema", name, list(fields), flush=True)
        return []
    found = []
    for record in reader:
        status = (record.get(status_key) or "").strip().upper() if status_key else "PUBLICADO"
        if status and status not in {"PUBLICADO", "PUBLICADA"}:
            continue
        raw_date = (record.get(date_key) or "").strip()
        if len(raw_date) == 8 and raw_date.isdigit():
            menu_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}"
        else:
            menu_date = raw_date[:10]
        if not menu_date:
            continue
        unit = (record.get(unit_key) or "São Paulo").strip() if unit_key else "São Paulo"
        age = (record.get(age_key) or "").strip() if age_key else ""
        meal = (record.get(meal_key) or "lunch").strip() if meal_key else "lunch"
        school = f"{unit} {age}".strip()
        for dish in dishes(record.get(menu_key) or ""):
            if dish not in body:
                continue
            found.append(
                {
                    "country": "Brazil",
                    "place": "São Paulo",
                    "province": "São Paulo",
                    "school": school,
                    "menu_date": menu_date,
                    "meal": meal,
                    "dish": dish,
                    "quote": dish,
                    "source_url": url,
                    "provider": "prefeitura.sp.gov.br",
                }
            )
    return found


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    files = resources()
    print("files", len(files), flush=True)
    total = 0
    with OUT.open("w", encoding="utf-8") as fh:
        for name, url in files:
            raw = get(url)
            body = raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
            try:
                items = rows_for(name, url, body)
            except csv.Error as exc:
                print("skip csv", name, exc, flush=True)
                continue
            for item in items:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            total += len(items)
            print(name, "rows", len(items), "total", total, flush=True)
            fh.flush()
    print("done", total, flush=True)


if __name__ == "__main__":
    main()
