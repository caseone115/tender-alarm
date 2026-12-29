#!/usr/bin/env python3
"""One-off (idempotent) repair: replace notice-ID titles with the description.

AusTender publishes many notices with the contract ID in the title field and the
real subject in `description`. etl.parse() now handles that on the way in; this
fixes rows already in the store so no refetch is needed.

Usage: fix_titles.py [--apply]
"""
from __future__ import annotations
import sqlite3, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from etl import display_title, looks_like_code  # noqa: E402

DB = Path(__file__).resolve().parent / "data" / "tenders.db"


def main():
    apply = "--apply" in sys.argv
    con = sqlite3.connect(DB)
    for table in ("contracts", "expiring"):
        rows = con.execute(f"SELECT ocid, title, description FROM {table}").fetchall()
        changes = []
        for ocid, title, desc in rows:
            if not looks_like_code(title):
                continue
            new = display_title(title, desc)
            if new and new != title:
                changes.append((new, ocid))
        print(f"{table}: {len(changes)} of {len(rows)} titles repaired")
        if apply and changes:
            con.executemany(f"UPDATE {table} SET title=? WHERE ocid=?", changes)
            con.commit()
    if not apply:
        print("dry run — pass --apply to write")


if __name__ == "__main__":
    main()
