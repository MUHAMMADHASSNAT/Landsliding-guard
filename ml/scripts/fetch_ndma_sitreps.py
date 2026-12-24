"""Search NDMA monsoon daily situation reports (sitreps) for Murree / Kotli Sattian landslide rows.

NDMA publishes one PDF per day during the monsoon at https://ndma.gov.pk/sitreps?cat_id=3
(public, no account). Each sitrep has tables of deaths/injuries per district with a
"Cause of Death" (e.g. "Land Sliding") and house damage. They give a DATE and a DISTRICT,
never a location, so the output is used only as dated evidence (e.g. for the rain rule),
never as map points.

  .venv\\Scripts\\python ml\\scripts\\fetch_ndma_sitreps.py [--pages 11]

  raw PDFs : data/raw/ndma/*.pdf          (git-ignored, re-downloadable)
  output   : data/murree/ndma_sitrep_mentions.csv  one row per matching text line
             data/murree/ndma_sitrep_index.csv     every sitrep read (url, report date, status)
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "ndma"
OUT = ROOT / "data" / "murree" / "ndma_sitrep_mentions.csv"
INDEX = ROOT / "data" / "murree" / "ndma_sitrep_index.csv"
LIST_URL = "https://ndma.gov.pk/sitreps?cat_id=3&page={page}"
UA = {"User-Agent": "Mozilla/5.0 (student research; open data)"}
DISTRICTS = re.compile(r"\b(murree|kotli\s*sattian)\b", re.I)
SLIDE = re.compile(r"land\s*slid", re.I)
DATE = re.compile(r"Dated:?\s*(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(20\d\d)")
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}


def list_pdfs(client: httpx.Client, pages: int) -> list[str]:
    urls: list[str] = []
    for p in range(1, pages + 1):
        try:
            html = client.get(LIST_URL.format(page=p)).text
        except httpx.HTTPError as e:
            print(f"listing page {p} failed: {e}", file=sys.stderr)
            continue
        found = re.findall(r"https?://(?:www\.)?ndma\.gov\.pk/+storage/sitreps?/[A-Za-z]+\d{4}/[A-Za-z0-9]+\.pdf", html)
        new = [u.replace("//storage", "/storage") for u in dict.fromkeys(found) if u not in urls]
        urls += new
        print(f"listing page {p}: {len(new)} PDFs")
        if not new:
            break
        time.sleep(1)
    return urls


def pdf_text(path: Path) -> str:
    import pypdf

    r = pypdf.PdfReader(str(path))
    return "\n".join((pg.extract_text() or "") for pg in r.pages)


def report_date(text: str) -> str:
    m = DATE.search(text)
    if not m or m.group(2).lower() not in MONTHS:
        return ""
    return f"{m.group(3)}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=11)
    a = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    rows, index = [], []
    with httpx.Client(headers=UA, timeout=60, follow_redirects=True) as client:
        urls = list_pdfs(client, a.pages)
        for u in urls:
            f = RAW / u.rsplit("/", 1)[-1]
            status = "ok"
            if not f.exists():
                try:
                    r = client.get(u)
                    r.raise_for_status()
                    f.write_bytes(r.content)
                    time.sleep(0.5)
                except httpx.HTTPError as e:
                    index.append({"url": u, "report_date": "", "status": f"download failed: {e}"})
                    continue
            try:
                text = pdf_text(f)
            except Exception as e:  # noqa: BLE001
                index.append({"url": u, "report_date": "", "status": f"unreadable: {type(e).__name__}"})
                continue
            d = report_date(text)
            n = 0
            for line in text.splitlines():
                if DISTRICTS.search(line) and "Main Murree Road" not in line:   # NDMA HQ address
                    rows.append({"report_date": d, "district_match": DISTRICTS.search(line).group(1).title(),
                                 "landslide_in_line": bool(SLIDE.search(line)), "line": " ".join(line.split())[:300],
                                 "url": u})
                    n += 1
            index.append({"url": u, "report_date": d, "status": status if text.strip() else "no text layer",
                          "murree_lines": n})
    for path, data, fields in ((OUT, rows, ["report_date", "district_match", "landslide_in_line", "line", "url"]),
                               (INDEX, index, ["url", "report_date", "status", "murree_lines"])):
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(data)
    print(f"sitreps listed: {len(urls)}, read: {sum(1 for i in index if i['status'] == 'ok')}, "
          f"Murree/Kotli Sattian lines: {len(rows)} (with 'land sliding' on the line: "
          f"{sum(1 for r in rows if r['landslide_in_line'])})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
