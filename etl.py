#!/usr/bin/env python3
"""Fetch Australian Government contract awards from the AusTender OCDS API
into a local SQLite store.

API: https://api.tenders.gov.au/ocds/findByDates/contractPublished/<start>/<end>
Data is Commonwealth of Australia, CC-BY 3.0 AU (attribution required).

Usage:
  etl.py --days 90        # backfill/refresh the last N days
  etl.py --since 2026-01-01
"""
from __future__ import annotations
import argparse, json, sqlite3, ssl, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "tenders.db"
BASE = "https://api.tenders.gov.au/ocds/findByDates/contractPublished/{}/{}"
CTX = ssl.create_default_context()

SCHEMA = """
CREATE TABLE IF NOT EXISTS contracts (
  ocid TEXT PRIMARY KEY,
  cn_id TEXT, title TEXT, description TEXT,
  agency TEXT, agency_slug TEXT,
  supplier TEXT, supplier_slug TEXT,
  supplier_abn TEXT,
  value REAL, category TEXT, category_code TEXT,
  state TEXT,
  published TEXT, start_date TEXT, end_date TEXT,
  method TEXT, url TEXT
);
CREATE TABLE IF NOT EXISTS fetch_log (window TEXT PRIMARY KEY, fetched TEXT, rows INTEGER);
CREATE INDEX IF NOT EXISTS idx_contracts_pub ON contracts(published);
CREATE INDEX IF NOT EXISTS idx_contracts_agency ON contracts(agency_slug);
CREATE INDEX IF NOT EXISTS idx_contracts_supplier ON contracts(supplier_slug);
CREATE INDEX IF NOT EXISTS idx_contracts_cat ON contracts(category_code);
"""


def get_json(url: str):
    """GET one page of OCDS JSON, retrying transients. None on failure."""
    req = urllib.request.Request(url, headers={"User-Agent": "TenderAlarm/1.0 (data.gov.au OCDS client)"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90, context=CTX) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 400:
                return "400"  # the API's "nothing for this window" answer
            print(f"  retry {url[:90]} ({attempt+1}): {e}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
        except Exception as e:  # noqa
            print(f"  retry {url[:90]} ({attempt+1}): {e}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    return None


PAGE_CAP = 100
MAX_PAGES = 60


def fetch_window(start_iso: str, end_iso: str) -> tuple[list[dict], bool]:
    """Fetch a whole window, following the API's links.next cursor.

    The endpoint serves 100 records per page. Following the cursor is the only
    way to get a busy day in full. Returns (releases, complete) where complete
    is False if pagination stopped early (error or page cap) so the caller can
    retry that window on the next run instead of treating it as done.
    """
    url = BASE.format(start_iso, end_iso)
    rels: list[dict] = []
    for _ in range(MAX_PAGES):
        data = get_json(url)
        if data == "400":
            return rels, True  # API says there is nothing in this window
        if data is None:
            return rels, False
        rels.extend(data.get("releases") or [])
        nxt = ((data.get("links") or {}) or {}).get("next")
        if not nxt:
            return rels, True
        url = nxt
    return rels, False


def fetch(day: date, start_iso: str | None = None, end_iso: str | None = None) -> tuple[list[dict], bool]:
    if start_iso is None:
        start_iso = f"{day.isoformat()}T00:00:00Z"
    if end_iso is None:
        end_iso = f"{(day + timedelta(days=1)).isoformat()}T00:00:00Z"
    return fetch_window(start_iso, end_iso)


def slug(s: str) -> str:
    import re
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return re.sub(r"-+", "-", s)


def categorise(code: str) -> str:
    """UNSPSC family -> plain-English category (top two digits)."""
    return FAMILIES.get((code or "")[:2], "Other goods and services")


FAMILIES = {
    "10": "Live animals and plants", "11": "Mineral and textile materials", "12": "Chemicals",
    "13": "Rubber and plastics", "14": "Paper and packaging", "15": "Fuels and lubricants",
    "20": "Mining and drilling machinery", "21": "Farming and forestry machinery",
    "22": "Building and construction machinery", "23": "Industrial manufacturing machinery",
    "24": "Material handling and storage", "25": "Vehicles and transport equipment",
    "26": "Power generation and distribution", "27": "Tools and general machinery",
    "30": "Structures and building components", "31": "Manufacturing components",
    "32": "Electronic components", "39": "Electrical systems and lighting", "40": "Distribution and conditioning",
    "41": "Laboratory and measuring equipment", "42": "Medical equipment", "43": "Information technology",
    "44": "Office equipment and supplies", "45": "Printing and publishing", "46": "Defence and security",
    "47": "Cleaning equipment and supplies", "48": "Service industry equipment",
    "49": "Sports and recreational equipment", "50": "Food and beverage", "51": "Drugs and pharmaceuticals",
    "52": "Domestic appliances", "53": "Personal care", "54": "Timepieces and jewellery",
    "55": "Published products", "56": "Furniture", "60": "Musical and educational equipment",
    "64": "Financial instruments", "70": "Farming and fishing services", "71": "Mining services",
    "72": "Building and facility services", "73": "Industrial production services",
    "76": "Industrial cleaning services", "77": "Environmental services", "78": "Transportation services",
    "80": "Management and business professionals", "81": "Engineering and research",
    "82": "Editorial and media services", "83": "Public utilities", "84": "Financial and insurance services",
    "85": "Healthcare services", "86": "Education and training", "90": "Travel and accommodation",
    "91": "Personal and domestic services", "92": "Defence and public safety services",
    "93": "Politics and civic affairs", "94": "Organisations and clubs", "95": "Land and buildings",
}


def looks_like_code(t: str) -> bool:
    """True when AusTender put the notice ID in the title field instead of a name.

    Roughly 9 in 10 contract notices carry their own ID as the title (e.g.
    "4600030815", "ATDSEN") with the real subject in `description`. Showing the
    ID as the page heading is useless to a reader and to a search engine.
    """
    t = (t or "").strip()
    if not t or len(t) > 16 or " " in t:
        return False
    if any(ch.islower() for ch in t):
        return False
    return any(ch.isdigit() for ch in t) or t.isupper()


def display_title(title: str, description: str) -> str:
    title = (title or "").strip()
    desc = (description or "").strip()
    if looks_like_code(title) and desc:
        if len(desc) <= 140:
            return desc
        return desc[:140].rsplit(" ", 1)[0].rstrip(",;:-") + "…"
    return title


def parse(rel: dict) -> dict | None:
    contract = (rel.get("contracts") or [{}])[0]
    award = (rel.get("awards") or [{}])[0]
    parties = rel.get("parties") or []
    buyer = next((p for p in parties if "procuringEntity" in (p.get("roles") or [])), None)
    supplier = next((p for p in parties if "supplier" in (p.get("roles") or [])), None)
    if not buyer:
        return None
    items = contract.get("items") or []
    code = ""
    for it in items:
        c = (it or {}).get("classification") or {}
        if c.get("id"):
            code = c["id"]
            break
    val = (contract.get("value") or {}).get("amount")
    try:
        value = float(val) if val is not None else None
    except Exception:
        value = None
    addr = (buyer.get("address") or {}) or {}
    raw_title = (contract.get("title") or "").strip()
    raw_desc = (contract.get("description") or "").strip()
    return {
        "ocid": rel.get("ocid"),
        "cn_id": contract.get("id") or rel.get("ocid"),
        "title": display_title(raw_title, raw_desc) or "(no title published)",
        "description": raw_desc,
        "agency": (buyer.get("name") or "").strip(),
        "agency_slug": slug(buyer.get("name") or ""),
        "supplier": (supplier or {}).get("name", "").strip(),
        "supplier_slug": slug((supplier or {}).get("name", "")),
        "supplier_abn": next((i.get("id") for i in ((supplier or {}).get("additionalIdentifiers") or [])
                              if i.get("scheme") == "AU-ABN"), ""),
        "value": value,
        "category": categorise(code),
        "category_code": code,
        "state": addr.get("region", "") or "",
        "published": rel.get("date", ""),
        "start_date": (contract.get("period") or {}).get("startDate", ""),
        "end_date": (contract.get("period") or {}).get("endDate", ""),
        "method": (rel.get("tender") or {}).get("procurementMethodDetails", "") or "",
        "url": f"https://www.tenders.gov.au/cn/show/{contract.get('id','')}",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=0)
    ap.add_argument("--since")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--force", action="store_true", help="refetch even windows already complete")
    ap.add_argument("--include-today", action="store_true",
                    help="also fetch today's (still incomplete) window so same-day awards appear on the site; "
                         "that window stays complete=0 so it is refetched in full tomorrow")
    args = ap.parse_args()
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(fetch_log)")}
    if "complete" not in cols:
        con.execute("ALTER TABLE fetch_log ADD COLUMN complete INTEGER DEFAULT 0")
    today = date.today()
    if args.since:
        start = date.fromisoformat(args.since)
    else:
        start = today - timedelta(days=(args.days or 7))
    windows = []
    d = start
    end_day = today + timedelta(days=1) if args.include_today else today
    while d < end_day:
        windows.append(d.isoformat())
        d += timedelta(days=1)
    todo = []
    for w in windows:
        row = con.execute("SELECT rows, complete FROM fetch_log WHERE window=?", (w,)).fetchone()
        if not args.force and row and row[1] == 1:
            continue  # fully paginated already
        todo.append(w)
    print(f"{len(todo)} windows to fetch of {len(windows)}", flush=True)
    total = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        results = ex.map(fetch, [date.fromisoformat(w) for w in todo])
        for w, (rels, complete) in zip(todo, results):
            rows = [parse(r) for r in rels]
            rows = [r for r in rows if r and r["ocid"]]
            con.executemany("""INSERT OR REPLACE INTO contracts
              (ocid, cn_id, title, description, agency, agency_slug, supplier, supplier_slug,
               supplier_abn, value, category, category_code, state, published, start_date, end_date, method, url)
              VALUES (:ocid,:cn_id,:title,:description,:agency,:agency_slug,:supplier,:supplier_slug,
               :supplier_abn,:value,:category,:category_code,:state,:published,:start_date,:end_date,:method,:url)""", rows)
            con.execute("INSERT OR REPLACE INTO fetch_log (window, fetched, rows, complete) VALUES (?,?,?,?)",
                        (w, datetime.now(timezone.utc).isoformat(timespec="seconds"), len(rows),
                         1 if (complete and w != today.isoformat()) else 0))
            con.commit()
            total += len(rows)
            print(f"{w}: {len(rows)} contracts{' (partial)' if not complete else ''}", flush=True)
    n = con.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
    inc = con.execute("SELECT COUNT(*) FROM fetch_log WHERE complete=0").fetchone()[0]
    print(f"new rows {total}; total in store {n}; incomplete windows {inc}")


if __name__ == "__main__":
    main()
