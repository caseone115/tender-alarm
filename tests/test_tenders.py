#!/usr/bin/env python3
"""Offline test for the open-tender pages (sitegen_tenders.py).

Runs on the archived AusTender fixtures in tests/fixtures, with the close dates
shifted into the future so the test does not decay, and a handful of fake award
rows for the category cross-links. No network, no database.

Usage: python3 tests/test_tenders.py
"""
from __future__ import annotations
import json, re, shutil, sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))

import atm, sitegen, sitegen_tenders  # noqa: E402

ACT = ZoneInfo("Australia/Canberra")
TMP = HERE / "_tmp_tenders"


def main() -> int:
    recs, _total = atm.parse_list((HERE / "fixtures" / "atm_list_2026-06-25.html").read_text(errors="replace"))
    now = datetime.now(ACT)
    for i, r in enumerate(recs):
        r["close_at"] = (now + timedelta(days=i + 1)).replace(hour=14, minute=0, second=0, microsecond=0).isoformat()
        r["published"] = (now - timedelta(days=2)).isoformat()
    closed = dict(recs[0], uuid="00000000-0000-0000-0000-000000000000", title="Closed tender must be dropped",
                  close_at=(now - timedelta(days=1)).isoformat())
    payload = {"fetched_at": now.isoformat(timespec="seconds"), "source": "test",
               "count": len(recs) + 1, "atms": recs + [closed]}

    # five fake awards in a category AusTender's ATM listing really uses
    cat = "Management advisory services"
    rows = [{"category_code": "80101700", "category": cat, "title": f"Award {i}", "value": 1000 * i,
             "agency": "Test Agency", "agency_slug": "test-agency", "supplier": "Test Supplier",
             "supplier_slug": "test-supplier", "published": "2026-12-20T00:00:00+11:00",
             "cn_id": f"CN{i}", "ocid": f"ocds-{i}"} for i in range(1, 6)]
    # force the title map to find that code
    sitegen_tenders.build_category_index.__globals__["unspsc"]._cache = None

    if TMP.exists():
        shutil.rmtree(TMP)
    urls = sitegen_tenders.build(TMP, payload, rows, sitegen.write, sitegen.BAND, sitegen.BASE_URL)
    pages = sorted(TMP.rglob("*.html"))
    assert len(pages) == len(urls), (len(pages), len(urls))

    html = {p: p.read_text(encoding="utf-8") for p in pages}
    titles = [re.search(r"<title>(.*?)</title>", h).group(1) for h in html.values()]
    descs = [re.search(r'<meta name="description" content="(.*?)">', h).group(1) for h in html.values()]
    assert len(set(titles)) == len(titles), "duplicate titles"
    assert len(set(descs)) == len(descs), "duplicate descriptions"
    assert all(t and d for t, d in zip(titles, descs)), "empty title or description"

    assert not any("closed-tender-must-be-dropped" in p.name for p in pages), "a closed tender was published"
    assert any(p.name == "index.html" and p.parent.name == "tenders" for p in pages), "no hub"
    assert any("closing-soon" in p.name for p in pages), "no closing-soon page"
    assert any(p.parent.name == "agency" for p in pages), "no agency pages"
    assert any(p.parent.name == "category" for p in pages), "no category pages"

    # every relative link inside the section resolves
    broken = []
    for p, h in html.items():
        for href in re.findall(r'href="([^"]+)"', h):
            if href.startswith(("http", "//", "mailto:", "#", "/")):
                continue
            target = (p.parent / href.split("#")[0]).resolve()
            if not (target.is_file() or (target.is_dir() and (target / "index.html").is_file())):
                broken.append((p.name, href))
    # links out to the award side of the site are not in this tmp tree
    allowed_out = ("contracts/", "category/80101700.html", "expiring.html", "index.html",
                   "agency/test-agency.html", "../style.css", "../calendar.html",
                   "../agencies.html", "../suppliers.html", "../categories.html", "about.html",
                   "guides/what-is-an-approach-to-market.html")
    broken = [(a, b) for a, b in broken if not any(o in b for o in allowed_out)]
    assert not broken, broken[:5]
    print(f"ok: {len(pages)} tender pages, {len(recs)} open + 1 dropped, unique titles/descs, links resolve")
    shutil.rmtree(TMP, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
