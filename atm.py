#!/usr/bin/env python3
"""Fetch AusTender's CURRENT approach-to-market (open tender) list into data/atms.json.

The OCDS API only carries contract *awards*; open opportunities live on the public
website, which renders them server-side:

  https://www.tenders.gov.au/atm              15 per page, ?page=N for the rest
  https://www.tenders.gov.au/public_data/rss/rss.xml   every current item, with pubDate

The list page carries the structured fields (ATM ID, close date & time, agency,
category, description, last updated) and the link to the notice on tenders.gov.au;
the RSS feed supplies the publication date. Neither needs an account or an API key.

Usage:
  python3 atm.py                 # fetch live and write data/atms.json
  python3 atm.py --parse FILE    # parse a saved HTML page and print a summary
  python3 atm.py --max-pages 20
"""
from __future__ import annotations
import argparse, html, json, re, sys, time, urllib.error, urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "atms.json"
BASE = "https://www.tenders.gov.au"
LIST = BASE + "/atm"
FEED = BASE + "/public_data/rss/rss.xml"
ACT = ZoneInfo("Australia/Canberra")
UA = "TenderAlarm/1.0 (public data; contact: caseone@hotmail.co.uk)"

BLOCK_START = '<div class="boxEQH">'
BLOCK_END = '<div class="text-center pc">'


class Shutdown(Exception):
    pass


def get(url: str, tries: int = 2) -> str:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xml"})
            with urllib.request.urlopen(req, timeout=45) as r:
                body = r.read().decode("utf-8", "replace")
            if "Planned Shutdown" in body and len(body) < 20000:
                raise Shutdown("AusTender is serving its planned-shutdown page")
            return body
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace") if hasattr(e, "read") else ""
            if e.code == 403 and "Planned Shutdown" in body:
                raise Shutdown("AusTender is serving its planned-shutdown page (HTTP 403)")
            last = f"HTTP {e.code} for {url}"
        except Shutdown:
            raise
        except Exception as e:  # timeouts, DNS, reset
            last = f"{type(e).__name__}: {e} for {url}"
        time.sleep(3 + 3 * i)
    raise RuntimeError(last or f"failed to fetch {url}")


def strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    s = s.replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


def parse_when(text: str) -> str | None:
    """'25-Jun-2026 2:00 pm (ACT Local Time)' -> ISO 8601 with the Canberra offset."""
    t = strip_tags(text)
    t = re.sub(r"\(ACT Local Time\)", "", t, flags=re.I)
    t = t.replace("Last Updated:", "")
    t = re.sub(r"\s+", " ", t).strip()
    for fmt in ("%d-%b-%Y %I:%M %p", "%d-%b-%Y %I:%M%p", "%d-%b-%Y"):
        try:
            dt = datetime.strptime(t, fmt)
            if fmt == "%d-%b-%Y":  # close date with no time -> end of day ACT
                dt = dt.replace(hour=23, minute=59)
            return dt.replace(tzinfo=ACT).isoformat()
        except ValueError:
            continue
    return None


def parse_list(page: str) -> tuple[list[dict], int | None]:
    """Parse one /atm listing page. Returns (records, total_records)."""
    total = None
    m = re.search(r"of\s*<strong>\s*([\d,]+)\s*</strong>\s*records", page)
    if m:
        total = int(m.group(1).replace(",", ""))
    i, j = page.find(BLOCK_START), page.find(BLOCK_END)
    if i < 0:
        return [], total
    body = page[i : j if j > i else len(page)]
    out = []
    for chunk in body.split('<div class="row">')[1:]:
        if "listInner" not in chunk:
            continue
        title_m = re.search(r'<p class="lead"[^>]*>(.*?)</p>', chunk, re.S)
        title = strip_tags(title_m.group(1)) if title_m else ""
        fields = {}
        for label, value in re.findall(
            r"<span>(.*?)</span>\s*<div class=\"list-desc-inner\">(.*?)</div>", chunk, re.S
        ):
            fields[strip_tags(label).rstrip(":").strip().lower()] = value
        link = re.search(r'href="(/(?:Atm|Advert)/Show/([0-9a-fA-F-]{36}))"', chunk)
        if not link or not title:
            continue
        last = re.search(r'<div class="last-updated">(.*?)</div>', chunk, re.S)
        out.append(
            {
                "uuid": link.group(2),
                "source": link.group(1).split("/")[1],
                "notice_url": BASE + link.group(1),
                "title": title,
                "atm_id": strip_tags(fields.get("atm id", "")),
                "agency": strip_tags(fields.get("agency", "")),
                "category": strip_tags(fields.get("category", "")),
                "description": strip_tags(fields.get("description", "")),
                "close_at": parse_when(fields.get("close date & time", "") or fields.get("close date & time", "")),
                "close_raw": strip_tags(fields.get("close date & time", "")),
                "last_updated": parse_when(last.group(1)) if last else None,
                "published": None,
            }
        )
    return out, total


def parse_feed(xml: str) -> dict[str, dict]:
    """guid/uuid -> {published, feed_description, title, notice_url} from the current ATM RSS feed."""
    out = {}
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
        g = re.search(r"<guid>(.*?)</guid>", item, re.S)
        if not g:
            continue
        guid = strip_tags(g.group(1))
        uuid_m = re.search(r"([0-9a-fA-F-]{36})", guid)
        if not uuid_m:
            continue
        pub = re.search(r"<pubDate>(.*?)</pubDate>", item, re.S)
        desc = re.search(r"<description>(.*?)</description>", item, re.S)
        ttl = re.search(r"<title>(.*?)</title>", item, re.S)
        published = None
        if pub:
            try:
                published = datetime.strptime(
                    strip_tags(pub.group(1)), "%a, %d %b %Y %H:%M:%S %Z"
                ).replace(tzinfo=ZoneInfo("UTC")).astimezone(ACT).isoformat()
            except ValueError:
                published = None
        out[uuid_m.group(1)] = {
            "published": published,
            "feed_description": strip_tags(html.unescape(desc.group(1))) if desc else "",
            "title": strip_tags(html.unescape(ttl.group(1))) if ttl else "",
            "notice_url": strip_tags(guid),
        }
    return out


def fetch_all(max_pages: int = 30) -> list[dict]:
    records: list[dict] = []
    seen = set()
    total = None
    page = 1
    while page <= max_pages:
        url = LIST if page == 1 else f"{LIST}?page={page}"
        body = get(url)
        recs, tot = parse_list(body)
        if tot:
            total = tot
        if not recs:
            break
        for r in recs:
            if r["uuid"] not in seen:
                seen.add(r["uuid"])
                records.append(r)
        if total and len(records) >= total:
            break
        if not total and len(recs) < 15:
            break
        page += 1
    try:
        feed = parse_feed(get(FEED))
        for r in records:
            f = feed.get(r["uuid"])
            if f:
                r["published"] = f["published"]
                if f["feed_description"] and len(f["feed_description"]) > len(r["description"]):
                    r["description"] = f["feed_description"]
        known = {r["uuid"] for r in records}
        for uuid, f in feed.items():
            if uuid in known or not f["title"]:
                continue
            # feed-only item: the listing did not show it (new since the last page
            # render, or filtered off the list). Keep it, but with no close date yet.
            records.append(
                {
                    "uuid": uuid,
                    "source": "feed",
                    "notice_url": f["notice_url"],
                    "title": f["title"],
                    "atm_id": "",
                    "agency": "",
                    "category": "",
                    "description": f["feed_description"],
                    "close_at": None,
                    "close_raw": "",
                    "last_updated": None,
                    "published": f["published"],
                }
            )
    except (Shutdown, RuntimeError) as e:
        print(f"feed merge skipped: {e}", file=sys.stderr)
    records.sort(key=lambda r: (r["close_at"] or "9999", r["title"]))
    return records


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parse", help="parse a saved HTML file and print a summary")
    ap.add_argument("--max-pages", type=int, default=30)
    args = ap.parse_args()
    if args.parse:
        recs, total = parse_list(Path(args.parse).read_text(encoding="utf-8", errors="replace"))
        print(f"parsed {len(recs)} records (page total {total})")
        for r in recs[:2]:
            print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0
    try:
        recs = fetch_all(args.max_pages)
    except Shutdown as e:
        print(f"no fetch: {e}", file=sys.stderr)
        return 2
    payload = {
        "fetched_at": datetime.now(ACT).isoformat(timespec="seconds"),
        "source": LIST,
        "count": len(recs),
        "atms": recs,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {OUT} with {len(recs)} current ATMs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
