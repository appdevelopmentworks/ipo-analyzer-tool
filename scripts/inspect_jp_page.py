"""Quick helper to inspect JP IPO listing tables for mapping adjustments."""

from __future__ import annotations

import argparse

import requests
from selectolax.parser import HTMLParser


def inspect(url: str) -> None:
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    encoding = response.apparent_encoding or response.encoding or "utf-8"
    print(f"Detected encoding: {encoding}")
    text = response.content.decode(encoding, errors="ignore")
    tree = HTMLParser(text)
    tables = tree.css("table")
    print(f"Found {len(tables)} tables on {url}")
    for idx, table in enumerate(tables, start=1):
        header_nodes = table.css("thead tr th")
        if not header_nodes:
            first_row = table.css_first("tr")
            if first_row:
                header_nodes = first_row.css("th")
        headers = [node.text(separator=" ").strip() for node in header_nodes] if header_nodes else []
        print(f"Table {idx} headers: {headers}")
        rows = [row for row in table.css("tbody tr") if row.css("td")] or [row for row in table.css("tr") if row.css("td")]
        print(f"  data rows: {len(rows)}")
        if rows:
            first_row = [cell.text(separator=" ").strip() for cell in rows[0].css("td")]
            print(f"  first row values: {first_row}")
        print("-")


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect JP IPO listing page headers.")
    parser.add_argument("url", help="Target JP IPO list URL (e.g. https://www.ipokiso.com/company/2024.html)")
    args = parser.parse_args()
    inspect(args.url)


if __name__ == "__main__":
    main()
