#!/usr/bin/env python3
"""Fetch contracts that END in the next N days from the AusTender OCDS API.

Endpoint: findByDates/contractEnd/<from>/<to> — returns contract notices whose
contract period ends in the window. This is forward-looking data: contracts
that are about to expire, which is when the buyer has to go back to market.

Follows the API's cursor pagination (`links.next`) so a day with more than
100 records is collected completely.

Usage: etl_expiring.py [--days 365]
"""
from __future__ import annotations
import argparse, json, sqlite3, sys, time, urllib.request, ssl
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from etl import parse  # noqa: E402

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "tenders.db"
CTX = ssl.create_default_context()

SCHEMA = """
CREATE TABLE IF NOT EXISTS expiring (
  ocid TEXT PRIMARY KEY,
  cn_id TEXT, title TEXT, description TEXT,
  agency TEXT, agency_slug TEXT,
  supplier TEXT, supplier_slug TEXT, supplier_abn TEXT,
  value REAL, category TEXT, category_code TEXT, state TEXT,
  published TEXT, start_date TEXT, end_date TEXT,
  method TEXT, url TEXT
);
CREATE INDEX IF NOT EXISTS idx_exp_end ON expiring(end_date);
CREATE INDEX IF NOT EXISTS idx_exp_cat ON expiring(category_code);
CREATE TABLE IF NOT EXISTS fetch_log_end (window TEXT PRIMARY KEY, fetched TEXT, rows INTEGER);
"""


def get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "TenderAlarm/1.0 (data.gov.au OCDS client)"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90, context=CTX) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 400:
                return None
            time.sleep(2 * (attempt + 1))
        except Exception:
            time.sleep(2 * (attempt + 1))
    return None


def day_rows(day: str):
    url = ("https://api.tenders.gov.au/ocds/findByDates/contractEnd/"
           f"{day}T00:00:00Z/{(date.fromisoformat(day) + timedelta(days=1)).isoformat()}T00:00:00Z")
    rels, pages, nxt = [], 0, url
    while nxt and pages < 40:
        data = get_json(nxt)
        if not data:
            break
        rels.extend(data.get("releases") or [])
        nxt = ((data.get("links") or {}) or {}).get("next")
        pages += 1
    return day, rels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--start", default=None, help="ISO date to start from (default today)")
    args = ap.parse_args()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    start = date.fromisoformat(args.start) if args.start else date.today()
    days = [(start + timedelta(days=i)).isoformat() for i in range(args.days)]
    # skip days already collected non-empty
    todo = []
    for d in days:
        row = con.execute("SELECT rows FROM fetch_log_end WHERE window=?", (d,)).fetchone()
        if row and row[0] > 0:
            continue
        todo.append(d)
    total = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for day, rels in ex.map(day_rows, todo):
            rows = [r for r in (parse(x) for x in rels) if r and r["ocid"]]
            con.executemany("""INSERT OR REPLACE INTO expiring
              (ocid, cn_id, title, description, agency, agency_slug, supplier, supplier_slug,
               supplier_abn, value, category, category_code, state, published, start_date, end_date, method, url)
              VALUES (:ocid,:cn_id,:title,:description,:agency,:agency_slug,:supplier,:supplier_slug,
               :supplier_abn,:value,:category,:category_code,:state,:published,:start_date,:end_date,:method,:url)""", rows)
            con.execute("INSERT OR REPLACE INTO fetch_log_end (window, fetched, rows) VALUES (?,?,?)",
                        (day, datetime.now(timezone.utc).isoformat(timespec="seconds"), len(rows)))
            con.commit()
            total += len(rows)
            print(f"{day}: {len(rows)}", flush=True)
    n = con.execute("SELECT COUNT(*) FROM expiring").fetchone()[0]
    print(f"new rows {total}; total expiring in store {n}")


if __name__ == "__main__":
    main()
