"""Crawl municipal school-lunch CSVs published on the BODIK catalog.

A row is kept only when the dish text appears in that file line.
Contact files (phone, email, street) have no dish column and are skipped.
Output goes to drive E.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

OUT = Path(r"E:\school-lunches-data\japan.jsonl")
TMP = Path(r"E:\school-lunches-data\tmp-japan")
WORKERS = 6
lock = threading.Lock()
local = threading.local()
DATE_RE = re.compile(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})")
COMPACT_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
ERA_RE = re.compile(r"(令和|平成|昭和)(\d+|元)年(\d{1,2})月(\d{1,2})日")
ERA_BASE = {"令和": 2018, "平成": 1988, "昭和": 1925}


def session() -> requests.Session:
    current = getattr(local, "session", None)
    if current is None:
        current = requests.Session()
        current.headers.update({"User-Agent": "Mozilla/5.0"})
        local.session = current
    return current


def norm(name: str) -> str:
    return name.replace("\ufeff", "").replace("_", "").replace("＿", "").replace(" ", "").strip()


def index_of(header: list[str], keys: tuple[str, ...]) -> int | None:
    wanted = {norm(key) for key in keys}
    for index, name in enumerate(header):
        if norm(name) in wanted:
            return index
    return None


def cell(row: list[str], index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def iso_date(value: str) -> str:
    value = value.strip()
    match = DATE_RE.search(value)
    if match is None:
        match = COMPACT_RE.search(value)
    if match is None:
        era = ERA_RE.search(value)
        if era is None:
            return ""
        year = ERA_BASE[era.group(1)] + (1 if era.group(2) == "元" else int(era.group(2)))
        month = int(era.group(3))
        day = int(era.group(4))
    else:
        year, month, day = (int(part) for part in match.groups())
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return ""


def encoding_of(path: Path) -> str | None:
    sample = path.read_bytes()[:12000]
    for encoding in ("utf-8-sig", "cp932"):
        try:
            text = sample.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "料理名称" in text or "料理名" in text:
            return encoding
    return None


def rows_from(path: Path, source: str, org: str) -> list[dict]:
    encoding = encoding_of(path)
    if encoding is None:
        return []
    found = []
    seen = set()
    with path.open(encoding=encoding, newline="") as fh:
        header_line = fh.readline()
        if not header_line:
            return []
        header = next(csv.reader([header_line]))
        dish_at = index_of(header, ("料理名称", "料理名"))
        if dish_at is None:
            return []
        date_at = index_of(header, ("提供年月日", "日付", "年月日"))
        school_at = index_of(header, ("学校名称", "学校名"))
        city_at = index_of(header, ("学校所在地市区町村名", "市区町村名", "市町村名"))
        pref_at = index_of(header, ("学校所在地都道府県名", "都道府県名"))
        for line in fh:
            try:
                parsed = next(csv.reader([line]))
            except csv.Error:
                continue
            dish = cell(parsed, dish_at)
            menu_date = iso_date(cell(parsed, date_at))
            if len(dish) < 2 or not menu_date or dish not in line:
                continue
            school = cell(parsed, school_at) or org
            key = (school, menu_date, dish)
            if key in seen:
                continue
            seen.add(key)
            found.append(
                {
                    "country": "Japan",
                    "place": cell(parsed, city_at) or org,
                    "province": cell(parsed, pref_at),
                    "school": school,
                    "menu_date": menu_date,
                    "meal": "lunch",
                    "dish": dish,
                    "quote": dish,
                    "source_url": source,
                    "provider": "bodik",
                }
            )
    return found


def download(url: str, dest: Path) -> None:
    with session().get(url, timeout=180, stream=True) as resp:
        resp.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in resp.iter_content(1024 * 256):
                if chunk:
                    fh.write(chunk)


def resources() -> list[tuple[str, str, str]]:
    jobs = []
    seen = set()
    start = 0
    while True:
        result = session().get(
            "https://data.bodik.jp/api/3/action/package_search",
            params={"q": "学校給食", "rows": 100, "start": start},
            timeout=60,
        ).json()["result"]
        rows = result.get("results") or []
        for row in rows:
            title = row.get("title") or ""
            if "メタデータ" in title:
                continue
            org = ((row.get("organization") or {}).get("title") or "").strip()
            for resource in row.get("resources") or []:
                url = resource.get("url") or ""
                kind = str(resource.get("format") or "").upper()
                if kind not in {"CSV", ".CSV"} and not url.lower().split("?")[0].endswith(".csv"):
                    continue
                if not url or url in seen:
                    continue
                seen.add(url)
                jobs.append((org, title, url))
        if len(rows) < 100:
            break
        start += 100
    return jobs


def one(job: tuple[str, str, str], handle) -> int:
    org, _title, url = job
    dest = TMP / f"{threading.get_ident()}.csv"
    try:
        download(url, dest)
        rows = rows_from(dest, url, org)
    except Exception as exc:
        print("fail", type(exc).__name__, url[-70:], flush=True)
        return 0
    finally:
        dest.unlink(missing_ok=True)
    with lock:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)


def main() -> None:
    TMP.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    jobs = resources()
    print("files", len(jobs), flush=True)
    total = 0
    with OUT.open("w", encoding="utf-8") as handle:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for index, count in enumerate(pool.map(lambda job: one(job, handle), jobs), start=1):
                total += count
                if index % 25 == 0:
                    handle.flush()
                    print("files", index, "rows", total, flush=True)
        handle.flush()
    print("done", total, flush=True)


if __name__ == "__main__":
    main()
