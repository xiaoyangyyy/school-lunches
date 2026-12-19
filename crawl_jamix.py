"""Crawl public Jamix kitchen menus. One row is one dish on one day."""

from __future__ import annotations

import json
import ssl
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CTX = ssl.create_default_context()
OUT = DATA / "jamix_dishes.jsonl"
KEEP = ("koulu", "päiväkoti", "paivakoti", "lukio", "esiopetus", "skola", "daghem", "daycare", "school", "opisto", "gymnasi")


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60, context=CTX) as resp:
        return resp.read().decode("utf-8", "replace")


def keep(name: str, menu_type: str) -> bool:
    text = f"{name} {menu_type}".lower()
    return any(word in text for word in KEEP)


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    directory = json.loads(get("https://fi.jamix.cloud/apps/menuservice/rest/haku/public"))
    rows = 0
    kitchens = 0
    with OUT.open("a", encoding="utf-8") as fh:
        for customer in directory:
            cid = customer.get("customerId")
            for kitchen in customer.get("kitchens") or []:
                name = kitchen.get("kitchenName") or ""
                kid = kitchen.get("kitchenId")
                url = (
                    "https://fi.jamix.cloud/apps/menuservice/rest/haku/menu/"
                    f"{cid}/{kid}?lang=fi&date=20260101&date2=20261231"
                )
                try:
                    body = get(url)
                    data = json.loads(body)
                except Exception as exc:
                    print("fail", name, type(exc).__name__)
                    continue
                wrote = 0
                for block in data:
                    for menu_type in block.get("menuTypes") or []:
                        type_name = menu_type.get("menuTypeName") or ""
                        if not keep(name, type_name):
                            continue
                        for menu in menu_type.get("menus") or []:
                            for day in menu.get("days") or []:
                                raw_date = str(day.get("date") or "")
                                if len(raw_date) != 8:
                                    continue
                                menu_date = f"{raw_date[0:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
                                for option in day.get("mealoptions") or []:
                                    for item in option.get("menuItems") or []:
                                        dish = (item.get("name") or "").strip()
                                        if len(dish) < 2 or dish not in body:
                                            continue
                                        fh.write(
                                            json.dumps(
                                                {
                                                    "country": "Finland",
                                                    "place": kitchen.get("city") or "",
                                                    "province": "",
                                                    "school": name,
                                                    "menu_date": menu_date,
                                                    "meal": option.get("name") or type_name or "lunch",
                                                    "dish": dish,
                                                    "quote": dish,
                                                    "source_url": url,
                                                    "provider": "jamix",
                                                },
                                                ensure_ascii=False,
                                            )
                                            + "\n"
                                        )
                                        wrote += 1
                if wrote:
                    kitchens += 1
                    rows += wrote
                    print(f"{name} {wrote}", flush=True)
    print(f"jamix kitchens {kitchens} rows {rows}", flush=True)


if __name__ == "__main__":
    main()
