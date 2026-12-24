"""Read/write helpers for data/murree/inventory.csv.

Columns are the ones in the project brief plus location_accuracy. Scripts may only
write status="Unverified"; Verified/Rejected come from humans via the labelling page.
"""
from __future__ import annotations

import csv

from .config import MURREE

COLUMNS = ["id", "lat", "lon", "date", "date_accuracy", "type", "source", "source_url", "confidence",
           "status", "labelled_by", "verified_by", "notes", "location_accuracy"]
INVENTORY = MURREE / "inventory.csv"
ALLOWED_STATUS = {"Unverified", "Verified", "Rejected"}


def read() -> list[dict]:
    if not INVENTORY.exists():
        return []
    with INVENTORY.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(rows: list[dict]) -> None:
    INVENTORY.parent.mkdir(parents=True, exist_ok=True)
    with INVENTORY.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS})


def merge_rows(new_rows: list[dict], replace_prefix: str) -> None:
    """Replace script-made rows with this id prefix, but never touch rows a human has
    already Verified/Rejected (their status and verifier are kept)."""
    old = read()
    human = {r["id"]: r for r in old if r["id"].startswith(replace_prefix) and r["status"] != "Unverified"}
    kept = [r for r in old if not r["id"].startswith(replace_prefix)]
    for r in new_rows:
        if r.get("status") != "Unverified":
            raise ValueError("scripts may only write Unverified rows")
        kept.append(human.get(r["id"], r))
    write(kept)
