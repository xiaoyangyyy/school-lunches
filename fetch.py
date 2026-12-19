"""Fetch official school-menu pages and keep a text extract."""

from __future__ import annotations

import csv
import ssl
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
SEEDS = ROOT / "seeds.csv"
RAW = ROOT / "data" / "raw"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
CTX = ssl.create_default_context()


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1
        if tag in {"p", "li", "tr", "h1", "h2", "h3", "br", "div"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1
        if tag in {"p", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        text = data.strip()
        if text:
            self.parts.append(text + " ")


def fetch(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
        ctype = resp.headers.get("Content-Type", "")
        return resp.read(8_000_000), ctype


def html_text(body: bytes) -> str:
    parser = TextExtractor()
    parser.feed(body.decode("utf-8", errors="replace"))
    return "".join(parser.parts)


def pdf_text(path: Path) -> str:
    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(SEEDS.open(encoding="utf-8")))
    for row in rows:
        if (RAW / f"{row['id']}.txt").exists():
            continue
        try:
            body, ctype = fetch(row["url"])
        except Exception as exc:
            print("FAIL", row["id"], type(exc).__name__, exc)
            continue
        raw_path = RAW / f"{row['id']}.bin"
        raw_path.write_bytes(body)
        if row["kind"] == "pdf" or "pdf" in ctype.lower() or body[:4] == b"%PDF":
            text = pdf_text(raw_path)
        else:
            text = html_text(body)
        (RAW / f"{row['id']}.txt").write_text(text, encoding="utf-8")
        print(row["id"], len(text))


if __name__ == "__main__":
    main()
