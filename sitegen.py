#!/usr/bin/env python3
"""Static site generator for Tender Alarm.

Reads data/tenders.db (AusTender OCDS contract awards) and writes a static
site into docs/ for GitHub Pages. No dependencies.

AusTender data is (c) Commonwealth of Australia, CC-BY 3.0 AU.
"""
from __future__ import annotations
import bisect, html, json, shutil, sqlite3
from collections import defaultdict, Counter
from datetime import datetime, date
from pathlib import Path
import guides as guide_module
import trades as trades_module
import unspsc

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "tenders.db"
OUT = ROOT / "docs"
SITE = "Tender Alarm"
BASE_URL = "https://caseone115.github.io/tender-alarm"
ATTRIB = ("Data: AusTender contract notices, Department of Finance, "
          "CC-BY 3.0 AU. Category names: UNSPSC&reg; codes (UNDP). "
          "Not affiliated with the Australian Government.")

# Above-the-fold offer for the hub pages. The footer band on every page is
# below 40-70 rows of list, so on a phone the first screen carried no offer at
# all; this puts the product and the free PDF where a visitor lands.
BAND = ('<div class="band">'
        '<a class="b1" href="https://teeterbot.gumroad.com/l/tender-bid-kit">'
        '<strong>Government Tender Bid Kit &mdash; A$39</strong>'
        '<span>Bidding for one of these? The plain-English guide, the bid/no-bid scorer, '
        'a response outline in the order panels expect and the compliance checklist &rarr;</span></a>'
        '<a class="b2" href="https://teeterbot.gumroad.com/l/retender-calendar">'
        'Free: Re-tender Calendar (PDF)</a>'
        '</div>')

# A shorter band for the ~55k contract notice pages: most of them are reached
# from a search on the agency, the supplier or the notice itself, so the offer
# has to be on the first screen instead of below the facts table.
CONTRACT_BAND = ('<div class="band">'
                 '<a class="b1" href="https://teeterbot.gumroad.com/l/tender-bid-kit">'
                 '<strong>Bidding for government work? Tender Bid Kit &mdash; A$39</strong>'
                 '<span>The plain-English guide, the bid/no-bid scorer, a response outline and the '
                 'compliance checklist &rarr;</span></a>'
                 '<a class="b2" href="https://teeterbot.gumroad.com/l/retender-calendar">'
                 'Free: Re-tender Calendar (PDF)</a>'
                 '</div>')

# True only when an open-tender list has been captured: the header link to the
# /tenders section must never point at a page that was not built.
NAV_TENDERS = False

CSS = """
:root{--bg:#0d1117;--panel:#161b22;--line:#26303d;--ink:#e6edf3;--mut:#9aa7b4;--dim:#6e7b8a;--brand:#3fb950;--brand2:#2f81f7;--warn:#d29922}
*{box-sizing:border-box}html{color-scheme:dark}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif}
a{color:var(--brand2);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:1000px;margin:0 auto;padding:0 18px}
header{border-bottom:1px solid var(--line);background:#0b0f14;position:sticky;top:0;z-index:5}
header .wrap{display:flex;align-items:center;gap:18px;height:58px}
.logo{font-weight:750;letter-spacing:-.02em;color:var(--ink)}.logo span{color:var(--brand)}
nav{display:flex;gap:14px;margin-left:auto;flex-wrap:wrap}
nav a{color:var(--mut);font-size:14px}
h1{font-size:30px;letter-spacing:-.02em;margin:26px 0 8px}
h2{font-size:20px;margin:28px 0 10px}
p.lead{color:var(--mut);margin:0 0 18px;max-width:70ch}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;margin:12px 0}
.row{display:flex;justify-content:space-between;gap:14px;align-items:baseline}
.meta{color:var(--dim);font-size:13.5px}
.val{font-weight:700;white-space:nowrap}
ul.list{list-style:none;padding:0;margin:0}
ul.list li{padding:12px 0;border-bottom:1px solid var(--line)}
ul.list li:last-child{border-bottom:0}
ul.list a.t{color:var(--ink);font-weight:600}
.tag{display:inline-block;font-size:12px;color:var(--mut);border:1px solid var(--line);border-radius:999px;padding:1px 9px;margin-right:6px}
.tag.hot{color:var(--warn);border-color:#5a4326}
input.search{width:100%;padding:11px 14px;border-radius:10px;border:1px solid var(--line);background:#0b0f14;color:var(--ink);font-size:15px;margin:6px 0 14px}
.pager{display:flex;gap:10px;justify-content:center;margin:22px 0}
.pager a,.pager span{padding:8px 14px;border:1px solid var(--line);border-radius:8px;color:var(--mut);font-size:14px}
.cta{display:block;background:linear-gradient(135deg,#10261a,#0e1b2b);border:1px solid #24422e;border-radius:12px;padding:16px;margin:18px 0;color:var(--ink)}
.cta strong{color:#8ff0a4}
.cta.free{background:linear-gradient(135deg,#0e1b2b,#12243a);border-color:#24406e}
.cta.free strong{color:#8fbcff}
.band{display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between;background:linear-gradient(135deg,#10261a,#0e1b2b);border:1px solid #24422e;border-radius:12px;padding:12px 15px;margin:0 0 18px}
.band a.b1{color:var(--ink);text-decoration:none;min-width:min(100%,420px);flex:1 1 380px}
.band a.b1:hover{text-decoration:none}
.band a.b1 strong{display:block;color:#8ff0a4;font-size:15.5px}
.band a.b1 span{display:block;color:var(--mut);font-size:13.5px;line-height:1.45}
.band a.b2{font-size:13.5px;color:#8fbcff;border:1px solid #24406e;border-radius:8px;padding:8px 12px;white-space:nowrap}
footer{border-top:1px solid var(--line);margin-top:44px;padding:22px 0 40px;color:var(--dim);font-size:13px}
table.kv{width:100%;border-collapse:collapse}table.kv td{padding:8px 0;border-bottom:1px solid var(--line);vertical-align:top}
table.kv td:first-child{color:var(--dim);width:38%;font-size:14px}
@media(max-width:640px){h1{font-size:24px}header .wrap{height:auto;padding:10px 18px;flex-wrap:wrap}nav{margin-left:0}}
"""

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{canon}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<meta property="og:type" content="website">
<link rel="stylesheet" href="{root}style.css"></head><body>
<header><div class="wrap"><div class="logo">Tender<span>Alarm</span></div>
<nav><a href="{root}index.html">Latest</a>{navtenders}<a href="{root}expiring.html">Expiring</a><a href="{root}calendar.html">Free PDF</a><a href="{root}categories.html">Categories</a><a href="{root}trades.html">Trades</a><a href="{root}agencies.html">Agencies</a><a href="{root}suppliers.html">Suppliers</a><a href="{root}guides/index.html">Guides</a><a href="{root}about.html">About</a></nav>
</div></header>
<main class="wrap">{body}</main>
<div style="max-width:1000px;margin:26px auto 0;padding:0 18px">
<a class="cta free" href="https://teeterbot.gumroad.com/l/retender-calendar">
<strong>Free PDF:</strong> The Re-tender Calendar &mdash; the 150 largest government contracts ending in the next 90 days, with the agency, the scope and the incumbent supplier. No cost, instant download &rarr;</a>
<a class="cta" href="https://teeterbot.gumroad.com/l/tender-bid-kit">
<strong>Bidding for one of these?</strong> The Government Tender Bid Kit — the plain-English guide, the bid/no-bid scorer, a response outline in the order panels expect, and the compliance checklist. <strong>A$39</strong> &rarr;</a>
</div>
<footer><div>{attrib}</div></footer>
<script>(function(){{var A='https://abacus.jasoncameron.dev/hit/tender-alarm-2026/';
function p(k){{try{{fetch(A+k,{{mode:'no-cors',keepalive:true}}).catch(function(){{}})}}catch(e){{}}}}
try{{if(/^\\/(tender-alarm\\/)?(index\\.html|expiring\\.html|calendar\\.html|guides\\/.*)?$/.test(location.pathname)&&!sessionStorage.getItem('ta')){{sessionStorage.setItem('ta','1');p('hub-view')}}}}catch(e){{}}
document.addEventListener('click',function(e){{var a=e.target&&e.target.closest?e.target.closest('a[href*="gumroad.com"]'):null;
if(a){{p(a.href.indexOf('tender-bid-kit')>-1?'buy-click':'calendar-click')}}}},true);
}})()</script>
</body></html>"""


def esc(s):
    return html.escape(s or "", quote=True)


def money(v):
    if v is None:
        return "-"
    if v >= 1_000_000_000:
        return f"A${v/1_000_000_000:.1f}B"
    if v >= 1_000_000:
        return f"A${v/1_000_000:.2f}M"
    if v >= 1000:
        return f"A${v:,.0f}"
    return f"A${v:,.0f}"


def d(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).strftime("%d %b %Y")
    except Exception:
        return ""


def write(path: Path, title: str, desc: str, body: str, root: str, canon: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    navtenders = f'<a href="{root}tenders/index.html">Open tenders</a>' if NAV_TENDERS else ""
    path.write_text(PAGE.format(title=esc(title), desc=esc(desc), body=body,
                                attrib=ATTRIB, root=root, canon=canon,
                                navtenders=navtenders), encoding="utf-8")


def contract_item(c, root):
    bits = []
    if c["category"]:
        bits.append(f'<span class="tag">{esc(c["category"])}</span>')
    if c["state"]:
        bits.append(f'<span class="tag">{esc(c["state"])}</span>')
    return (f'<li><div class="row"><a class="t" href="{root}contracts/{esc(c["slug"])}.html">{esc(c["title"])}</a>'
            f'<span class="val">{money(c["value"])}</span></div>'
            f'<div class="meta">{esc(c["agency"])} &rarr; {esc(c["supplier"] or "supplier not published")} &middot; {d(c["published"])}</div>'
            f'<div>{"".join(bits)}</div></li>')


MONTH = "%B %Y"


def month_label(ym: str) -> str:
    try:
        return datetime.strptime(ym, "%Y-%m").strftime(MONTH)
    except Exception:
        return ym


def fam_slug(name: str) -> str:
    import re
    s = (name or "").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return re.sub(r"-+", "-", s) or "other"


LOCAL_SLUGS: set[str] = set()


def exp_item(c, root):
    slug = (c["cn_id"] or c["ocid"]).replace("/", "-")
    if slug in LOCAL_SLUGS:
        link = f'<a class="t" href="{root}contracts/{esc(slug)}.html">{esc(c["title"])}</a>'
    else:
        link = (f'<a class="t" href="{esc(c["url"])}" target="_blank" rel="nofollow">'
                f'{esc(c["title"])}</a>')
    return (f'<li><div class="row">{link}<span class="val">{money(c["value"])}</span></div>'
            f'<div class="meta">{esc(c["agency"])} &rarr; {esc(c["supplier"] or "supplier not published")}'
            f' &middot; ends {d(c["end_date"])}</div></li>')


def expiring_note(c, rel):
    """Small panel on a contract page when the contract period has not ended yet."""
    ed = c.get("end_date") or ""
    if not ed:
        return ""
    try:
        end = datetime.fromisoformat(ed.replace("Z", "+00:00")).date()
    except Exception:
        return ""
    today = date.today()
    days = (end - today).days
    if days < 0 or days > 400:
        return ""
    ym = ed[:7]
    month_link = (f'<a href="{rel}expiring/{ym}.html">See every contract expiring in {month_label(ym)}</a> &middot; '
                  if (OUT / "expiring" / f"{ym}.html").exists() else "")
    return (f'<div class="panel"><strong>This contract period ends {d(ed)}</strong> '
            f'({days} days away). When a Commonwealth contract ends the buyer has to go back to market. '
            f'{month_link}'
            f'<a href="{rel}expiring.html">all expiring contracts</a>.</div>')


def build_expiring(con):
    """Pages for contracts whose period ends in the next 12 months."""
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM expiring WHERE end_date >= date('now') ORDER BY end_date")]
    except sqlite3.OperationalError:
        return [], {}, {}
    if not rows:
        return [], {}, {}
    for r in rows:
        r["category"] = unspsc.name_for(r.get("category_code"), r.get("category"))
        r["ym"] = (r["end_date"] or "")[:7]
        r["fam"] = fam_slug(r["category"])
    by_ym = defaultdict(list)
    by_fam = defaultdict(list)
    by_ag = defaultdict(list)
    mf = defaultdict(list)   # (ym, fam) -> rows
    for r in rows:
        by_ym[r["ym"]].append(r)
        if r["category"]:
            by_fam[(r["fam"], r["category"])].append(r)
            mf[(r["ym"], r["fam"])].append(r)
        if r["agency_slug"]:
            by_ag[(r["agency_slug"], r["agency"])].append(r)
    total_val = sum(x["value"] or 0 for x in rows)
    fam_name = {fs: nm for (fs, nm) in by_fam}
    contract_agency_slugs = {r[0] for r in con.execute("SELECT DISTINCT agency_slug FROM contracts")}
    urls = []

    # ---- hub
    hub = [f'<h1>Australian Government contracts expiring in the next 12 months</h1>',
           f'<p class="lead">{len(rows):,} Commonwealth contracts worth {money(total_val)} reach their '
           f'end date between now and {month_label(sorted(by_ym)[-1])}. When a contract ends the buyer has to '
           f'go back to market — these are the re-tenders that are coming.</p>']
    hub.append(BAND)
    hub.append('<h2>By month</h2><ul class="list">')
    for ym in sorted(by_ym):
        items = by_ym[ym]
        v = sum(x["value"] or 0 for x in items)
        hub.append(f'<li><div class="row"><a class="t" href="expiring/{ym}.html">Contracts expiring in '
                   f'{month_label(ym)}</a><span class="val">{len(items):,}</span></div>'
                   f'<div class="meta">{money(v)} of contract value ending</div></li>')
    hub.append('</ul>')
    hub.append('<h2>By category</h2><ul class="list">')
    fams_all = sorted([(fs, nm, it) for (fs, nm), it in by_fam.items() if len(it) >= 10],
                      key=lambda t: -len(t[2]))
    for fs, nm, items in fams_all[:25]:
        hub.append(f'<li><div class="row"><a class="t" href="expiring/category/{fs}.html">{esc(nm)} — '
                   f'contracts expiring</a><span class="val">{len(items):,}</span></div></li>')
    hub.append('</ul>')
    hub.append(f'<p class="meta"><a href="expiring/categories.html">All {len(fams_all)} categories of '
               f'contract expiring</a></p>')
    hub.append('<h2>By agency (largest first)</h2><ul class="list">')
    for (sl, nm), items in sorted(by_ag.items(), key=lambda t: -len(t[1]))[:25]:
        hub.append(f'<li><div class="row"><a class="t" href="expiring/agency/{esc(sl)}.html">{esc(nm)}</a>'
                   f'<span class="val">{len(items):,}</span></div></li>')
    hub.append('</ul>')
    hub.append('<h2>Largest contracts expiring soon</h2><ul class="list">')
    hub.append("".join(exp_item(c, "") for c in sorted(rows, key=lambda x: -(x["value"] or 0))[:25]))
    hub.append('</ul>')
    hub.append('<div class="panel"><h2>Why an expiring contract matters</h2>'
               '<p>A contract that ends in the next 12 months is a procurement that has to be re-awarded — '
               'usually six to eighteen months before the end date, because the buyer must run the process first. '
               'Find the work you want, note who holds it today and when it runs out, and you know when to be '
               'ready. Contracts already extended are less likely to move; contracts ending with no extension '
               'are the opening.</p>'
               '<p>Values and dates are as published on AusTender. A contract may have been extended since '
               'this record was published. New to this? '
               '<a href="guides/contracts-expiring-soon.html">How to work backwards from an end date</a>.</p></div>')
    write(OUT / "expiring.html",
          f"Australian Government contracts expiring soon — {len(rows):,} ending in the next 12 months — {SITE}",
          f"{len(rows):,} Australian Government contracts worth {money(total_val)} expire in the next 12 months, "
          f"by month, category and agency.", "".join(hub), "", f"{BASE_URL}/expiring.html")
    urls.append("/expiring.html")

    # ---- month pages
    for ym in sorted(by_ym):
        items = by_ym[ym]
        v = sum(x["value"] or 0 for x in items)
        rel = "../"
        body = [f'<h1>Government contracts expiring in {month_label(ym)}</h1>',
                f'<p class="lead">{len(items):,} Commonwealth contracts worth {money(v)} end in '
                f'{month_label(ym)}. Largest first.</p>', BAND]
        fams = sorted({x["fam"] for x in items if x["category"]})
        fam_rows = []
        for fs in fams:
            sub = mf.get((ym, fs), [])
            if len(sub) >= 10:
                nm = next((x["category"] for x in items if x["fam"] == fs), fs)
                fam_rows.append((fs, nm, len(sub)))
        if fam_rows:
            body.append(f'<h2>By category</h2><ul class="list">')
            for fs, nm, cnt in sorted(fam_rows, key=lambda t: -t[2]):
                body.append(f'<li><div class="row"><a class="t" href="{ym}/{esc(fs)}.html">'
                            f'{esc(nm)} contracts expiring in {month_label(ym)}</a>'
                            f'<span class="val">{cnt}</span></div></li>')
            body.append('</ul>')
        body.append(f'<h2>Contracts ending in {month_label(ym)}</h2><ul class="list">')
        body.append("".join(exp_item(c, rel) for c in sorted(items, key=lambda x: -(x["value"] or 0))[:100]))
        body.append('</ul>')
        if len(items) > 100:
            body.append(f'<p class="meta">Showing the largest 100 of {len(items):,}. '
                        f'<a href="../expiring.html">All months</a>.</p>')
        write(OUT / "expiring" / f"{ym}.html",
              f"Government contracts expiring in {month_label(ym)} — {len(items):,} ending — {SITE}",
              f"{len(items):,} Australian Government contracts expire in {month_label(ym)}, "
              f"worth {money(v)}. Largest first.", "".join(body), "../", f"{BASE_URL}/expiring/{ym}.html")
        urls.append(f"/expiring/{ym}.html")

    # ---- month x family
    for (ym, fs), items in mf.items():
        if len(items) < 10:
            continue
        nm = items[0]["category"]
        v = sum(x["value"] or 0 for x in items)
        body = (f'<h1>{esc(nm)} contracts expiring in {month_label(ym)}</h1>'
                f'<p class="lead">{len(items):,} {esc(nm).lower()} contracts worth {money(v)} end in '
                f'{month_label(ym)}.</p>'
                f'<p class="meta"><a href="../{ym}.html">All contracts expiring in {month_label(ym)}</a> &middot; '
                f'<a href="../category/{fs}.html">{esc(nm)} expiring — all months</a></p>'
                + BAND + trades_module.category_panel(nm, "../../") +
                f'<ul class="list">' + "".join(exp_item(c, "../../") for c in
                                              sorted(items, key=lambda x: -(x["value"] or 0))[:100]) + '</ul>')
        write(OUT / "expiring" / ym / f"{fs}.html",
              f"{nm} contracts expiring in {month_label(ym)} — {SITE}",
              f"{len(items):,} {nm.lower()} contracts worth {money(v)} expire in {month_label(ym)}.",
              body, "../../", f"{BASE_URL}/expiring/{ym}/{fs}.html")
        urls.append(f"/expiring/{ym}/{fs}.html")

    # ---- family pages (all months)
    for (fs, nm), items in by_fam.items():
        if len(items) < 10:
            continue
        v = sum(x["value"] or 0 for x in items)
        body = [f'<h1>{esc(nm)} contracts expiring in the next 12 months</h1>',
                f'<p class="lead">{len(items):,} {esc(nm).lower()} contracts worth {money(v)} end in the next '
                f'year. Biggest first.</p>', BAND + trades_module.category_panel(nm, "../../")]
        bym = defaultdict(list)
        for c in items:
            bym[c["ym"]].append(c)
        body.append('<h2>By month</h2><ul class="list">')
        for ym in sorted(bym):
            if (ym, fs) in mf and len(mf[(ym, fs)]) >= 10:
                body.append(f'<li><div class="row"><a class="t" href="../{ym}/{fs}.html">'
                            f'{esc(nm)} contracts expiring in {month_label(ym)}</a>'
                            f'<span class="val">{len(bym[ym]):,}</span></div></li>')
            else:
                body.append(f'<li><div class="row"><span>{esc(nm)} contracts expiring in '
                            f'{month_label(ym)}</span>'
                            f'<span class="val">{len(bym[ym]):,}</span></div></li>')
        body.append('</ul>')
        body.append('<h2>Largest</h2><ul class="list">')
        body.append("".join(exp_item(c, "../../") for c in sorted(items, key=lambda x: -(x["value"] or 0))[:100]))
        body.append('</ul>')
        write(OUT / "expiring" / "category" / f"{fs}.html",
              f"{nm} contracts expiring — Australian Government — {SITE}",
              f"{len(items):,} Australian Government contracts in {nm} expire in the next 12 months.",
              "".join(body), "../../", f"{BASE_URL}/expiring/category/{fs}.html")
        urls.append(f"/expiring/category/{fs}.html")

    # ---- index of every category that has contracts expiring
    idx_body = [f'<h1>Contracts expiring by category</h1>',
                f'<p class="lead">{len(rows):,} Commonwealth contracts worth {money(total_val)} reach their end '
                f'date in the next 12 months. {len(fams_all)} UNSPSC categories, largest first — each one a '
                f're-tender that has to go back to market.</p><ul class="list">']
    for fs, nm, items in fams_all:
        v = sum(x["value"] or 0 for x in items)
        idx_body.append(f'<li><div class="row"><a class="t" href="category/{fs}.html">{esc(nm)}</a>'
                        f'<span class="val">{len(items):,}</span></div>'
                        f'<div class="meta">{money(v)} of contract value ending in the next 12 months</div></li>')
    idx_body.append('</ul><p class="meta"><a href="../expiring.html">All contracts expiring in the next '
                    '12 months</a></p>')
    write(OUT / "expiring" / "categories.html",
          f"Contracts expiring by category — {len(fams_all)} categories — {SITE}",
          f"Australian Government contracts ending in the next 12 months, by UNSPSC category: {len(rows):,} "
          f"contracts worth {money(total_val)}.", "".join(idx_body), "../", f"{BASE_URL}/expiring/categories.html")
    urls.append("/expiring/categories.html")

    # ---- agency pages
    for (sl, nm), items in by_ag.items():
        if len(items) < 10:
            continue
        v = sum(x["value"] or 0 for x in items)
        body = [f'<h1>{esc(nm)} — contracts expiring in the next 12 months</h1>',
                f'<p class="lead">{len(items):,} {esc(nm)} contracts worth {money(v)} end in the next year. '
                f'Biggest first.</p>', BAND]
        if sl in contract_agency_slugs:
            body.append(f'<p class="meta"><a href="../../agency/{esc(sl)}.html">All {esc(nm)} contracts '
                        f'awarded</a></p>')
        bym = defaultdict(list)
        for c in items:
            bym[c["ym"]].append(c)
        body.append('<h2>By month</h2><ul class="list">')
        for ym in sorted(bym):
            body.append(f'<li><div class="row"><span>{month_label(ym)}</span>'
                        f'<span class="val">{len(bym[ym]):,}</span></div></li>')
        body.append('</ul><h2>Largest contracts ending</h2><ul class="list">')
        body.append("".join(exp_item(c, "../../") for c in sorted(items, key=lambda x: -(x["value"] or 0))[:100]))
        body.append('</ul>')
        write(OUT / "expiring" / "agency" / f"{sl}.html",
              f"{nm} contracts expiring — {len(items):,} ending in the next 12 months — {SITE}",
              f"{len(items):,} {nm} contracts worth {money(v)} expire in the next 12 months.",
              "".join(body), "../../", f"{BASE_URL}/expiring/agency/{sl}.html")
        urls.append(f"/expiring/agency/{sl}.html")

    return urls, by_ag, by_ym


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("SELECT * FROM contracts ORDER BY published DESC, value DESC")]
    for r in rows:
        r["slug"] = (r["cn_id"] or r["ocid"]).replace("/", "-")
        r["category"] = unspsc.name_for(r.get("category_code"), r.get("category"))
    global LOCAL_SLUGS, NAV_TENDERS
    LOCAL_SLUGS = {r["slug"] for r in rows}

    # The open-tender section is only linked once an ATM list has been captured
    # (sitegen_tenders publishes /tenders from data/atms.json further down).
    NAV_TENDERS = (ROOT / "data" / "atms.json").exists()

    # Supplier page threshold: a company with a single small contract is a thin
    # page and there are thousands of them, so those are not generated. Two or
    # more contracts, or one contract worth A$100k+, is a real public record.
    sup_stats: dict[str, list] = {}
    for r in rows:
        s = r["supplier_slug"]
        if not s:
            continue
        e = sup_stats.setdefault(s, [0, 0.0])
        e[0] += 1
        e[1] += r["value"] or 0
    SUP_KEEP = {s for s, (n, v) in sup_stats.items() if n >= 2 or v >= 100_000}
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "style.css").write_text(CSS)

    # ---- expiring-soon pages (also gives agency pages their cross-link counts)
    exp_urls, exp_by_ag, exp_by_ym = build_expiring(con)

    # ---- index (paginated)
    per = 40
    pages = max(1, (len(rows) + per - 1) // per)
    for p in range(pages):
        chunk = rows[p * per:(p + 1) * per]
        items = "".join(contract_item(c, "") for c in chunk)
        body = (f'<h1>Australian Government contracts, awarded</h1>'
                f'<p class="lead">Every contract notice published by the Commonwealth, newest first — '
                f'{len(rows):,} contracts in the database. Who bought what, from whom, for how much.</p>'
                + (BAND if p == 0 else '')
                + ('<p class="panel">Work that is about to come back to market: '
                   '<a href="expiring.html">Australian Government contracts expiring in the next 12 months</a> '
                   '&mdash; by month, category and agency. Or read it by trade: '
                   '<a href="trades.html">government contracts by trade</a> &mdash; cleaning, IT, security, '
                   'environmental consulting, fuel supply and 32 trades in all.</p>' if p == 0 else '')
                + f'<input class="search" id="q" placeholder="Search agency, supplier, title or category...">'
                f'<ul class="list" id="list">{items}</ul>'
                f'<div class="pager">' + (f'<a href="{"index.html" if p == 1 else f"page-{p}.html"}">Previous</a>' if p else '') +
                (f'<a href="page-{p+2}.html">Next</a>' if p + 1 < pages else '') + '</div>'
                f'<script src="search.js"></script>')
        name = "index.html" if p == 0 else f"page-{p+1}.html"
        write(OUT / name, f"{SITE} — Australian Government contract awards" + (f" (page {p+1})" if p else ""),
              "Searchable list of Australian Government contract awards from AusTender: agency, supplier, value and date."
              + (f" Page {p+1} of {pages}." if p else ""),
              body, "", f"{BASE_URL}/" if p == 0 else f"{BASE_URL}/{name}")

    # ---- per contract
    # Context for each notice page: its neighbours in the agency's list, the
    # supplier's other awards, and its value rank inside the agency. This gives
    # every one of the ~55k pages its own sentences and a few links to pages
    # close to it, instead of the same boilerplate everywhere.
    ag_rows: dict[str, list] = defaultdict(list)
    su_rows: dict[str, list] = defaultdict(list)
    for c in rows:
        if c["agency_slug"]:
            ag_rows[c["agency_slug"]].append(c)
        if c["supplier_slug"]:
            su_rows[c["supplier_slug"]].append(c)
    ag_pos = {x["slug"]: i for lst in ag_rows.values() for i, x in enumerate(lst)}
    su_pos = {x["slug"]: i for lst in su_rows.values() for i, x in enumerate(lst)}
    ag_sorted = {s: sorted((x["value"] or 0) for x in lst) for s, lst in ag_rows.items()}
    exp_ag_slugs = {sl for (sl, _nm) in exp_by_ag if len(exp_by_ag[(sl, _nm)]) >= 10}

    def ordinal(n: int) -> str:
        if 10 <= n % 100 <= 20:
            suffix = "th"
        else:
            suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suffix}"

    # Page titles: title + agency + value repeats whenever the same scope and
    # value recur inside one agency (e.g. 295 Defence notices titled CRN01/2026
    # at A$0), and duplicate <title> tags compete with each other in search.
    # Where a title repeats, add the supplier, then the notice ID, so every one
    # of the 54,613 pages has its own title.
    base_title = {c["slug"]: f'{c["title"]} — {c["agency"]} — {money(c["value"])}' for c in rows}
    cnt1 = Counter(base_title.values())
    with_supplier = {c["slug"]: (base_title[c["slug"]] if cnt1[base_title[c["slug"]]] == 1
                                 else f'{base_title[c["slug"]]} — {c["supplier"] or c["cn_id"]}')
                     for c in rows}
    cnt2 = Counter(with_supplier.values())
    page_title = {s: (t if cnt2[t] == 1 else f'{t} — {s}') for s, t in with_supplier.items()}
    base_desc = {c["slug"]: f'Australian Government contract: {c["agency"]} awarded {c["title"]} to '
                            f'{c["supplier"] or "a supplier"} for {money(c["value"])}.' for c in rows}
    cntd = Counter(base_desc.values())
    page_desc = {s: (t if cntd[t] == 1 else t[:-1] + f' Contract notice {s}.') for s, t in base_desc.items()}

    # Trade landing page for each notice's category, where a trade page exists
    # (same test as the category pages): 54k notices linking to 32 trade hubs.
    trade_panel = {nm: trades_module.category_panel(nm, "../")
                   for nm in {r["category"] for r in rows}}

    for c in rows:
        rel = "../"
        kv = [
            ("Agency", f'<a href="{rel}agency/{esc(c["agency_slug"])}.html">{esc(c["agency"])}</a>' if c["agency_slug"] else "-"),
            ("Supplier", f'<a href="{rel}supplier/{esc(c["supplier_slug"])}.html">{esc(c["supplier"])}</a>'
             if c["supplier_slug"] and c["supplier_slug"] in SUP_KEEP
             else (esc(c["supplier"]) or "-")),
            ("Supplier ABN", esc(c["supplier_abn"]) or "-"),
            ("Value", money(c["value"])),
            ("Category", f'<a href="{rel}category/{esc(c["category_code"])}.html">{esc(c["category"])}</a>' if c["category_code"] else "-"),
            ("Contract notice", esc(c["cn_id"])),
            ("Published", d(c["published"])),
            ("Period", f'{d(c["start_date"])} to {d(c["end_date"])}' if c["start_date"] else "-"),
            ("Procurement method", esc(c["method"]) or "-"),
            ("State", esc(c["state"]) or "-"),
            ("Source", f'<a href="{esc(c["url"])}" rel="nofollow">AusTender contract notice</a>'),
        ]
        table = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in kv)
        # When the notice's own title was just its ID, the title is now the
        # description — don't print the same sentence twice on the page.
        desc_txt = (c["description"] or "").strip()
        title_txt = (c["title"] or "").strip()
        lead = f'<p class="lead">{esc(desc_txt)}</p>' if desc_txt and desc_txt != title_txt else ""
        # Where this notice sits among the agency's awards, by value.
        ctx = ""
        srt = ag_sorted.get(c["agency_slug"] or "")
        if srt and len(srt) >= 20 and (c["value"] or 0) > 0:
            rank = len(srt) - bisect.bisect_left(srt, c["value"])
            ctx = (f'<p class="meta">By value this is the {ordinal(rank)} largest of the '
                   f'{len(srt):,} {esc(c["agency"])} contract notices recorded here.</p>')
        # Neighbouring notices: same agency either side in time, and the
        # supplier's other awards. Unique per page, and a crawl path through the
        # oldest notices that a hub only links from its last page.
        more = ""
        alist = ag_rows.get(c["agency_slug"] or "", [])
        if len(alist) > 1:
            i = ag_pos[c["slug"]]
            near = alist[max(0, i - 2):i] + alist[i + 1:i + 3]
            more += (f'<div class="panel"><h2>More {esc(c["agency"])} contract notices</h2>'
                     f'<ul class="list">' + "".join(contract_item(x, rel) for x in near) + '</ul>'
                     f'<p class="meta"><a href="{rel}agency/{esc(c["agency_slug"])}.html">'
                     f'All {esc(c["agency"])} contracts awarded</a>'
                     + (f' &middot; <a href="{rel}expiring/agency/{esc(c["agency_slug"])}.html">'
                        f'expiring in the next 12 months</a>' if c["agency_slug"] in exp_ag_slugs else '')
                     + '</p></div>')
        slist = su_rows.get(c["supplier_slug"] or "", [])
        if len(slist) > 1 and c["supplier_slug"]:
            j = su_pos[c["slug"]]
            others = (slist[j + 1:j + 3] + slist[max(0, j - 2):j])[:3]
            more += (f'<div class="panel"><h2>Other contracts awarded to {esc(c["supplier"])}</h2>'
                     f'<ul class="list">' + "".join(contract_item(x, rel) for x in others) + '</ul>'
                     + (f'<p class="meta"><a href="{rel}supplier/{esc(c["supplier_slug"])}.html">'
                        f'All {esc(c["supplier"])} contracts</a></p>' if c["supplier_slug"] in SUP_KEEP else '')
                     + '</div>')
        body = (f'<h1>{esc(c["title"])}</h1>'
                + lead
                + CONTRACT_BAND
                + f'<div class="panel"><table class="kv">{table}</table></div>'
                + ctx
                + expiring_note(c, rel)
                + trade_panel.get(c["category"], "")
                + more
                + f'<p class="meta">Figures are as published by the procuring entity. '
                f'<a href="{rel}index.html">Back to the latest contracts</a>.</p>')
        write(OUT / "contracts" / f'{c["slug"]}.html', page_title[c["slug"]],
              page_desc[c["slug"]],
              body, rel, f"{BASE_URL}/contracts/{c['slug']}.html")

    # ---- aggregations
    ag = defaultdict(list); su = defaultdict(list); ca = defaultdict(list); st = defaultdict(list)
    for c in rows:
        if c["agency_slug"]: ag[(c["agency_slug"], c["agency"])].append(c)
        if c["supplier_slug"]: su[c["supplier_slug"]].append(c)
        if c["category_code"]: ca[(c["category_code"], c["category"])].append(c)
        if c["state"]: st[(c["state"], c["state"])].append(c)

    # Paginated listings: a big agency or category has thousands of notices, so
    # every contract gets an inbound link from its hub instead of only the
    # newest 60/80 being reachable.
    extra_urls: list[str] = []
    PER_AG, PER_CA = 60, 80

    for (slug, name), items in ag.items():
        tot = sum(x["value"] or 0 for x in items)
        sup = defaultdict(float); slug_of = {}
        for x in items:
            if x["supplier"]:
                sup[x["supplier"]] += x["value"] or 0
                slug_of[x["supplier"]] = x["supplier_slug"]
        top = sorted(sup.items(), key=lambda t: -t[1])[:8]
        npages = max(1, (len(items) + PER_AG - 1) // PER_AG)
        for p in range(npages):
            chunk = items[p * PER_AG:(p + 1) * PER_AG]
            fn = f"{slug}.html" if p == 0 else f"{slug}-{p+1}.html"
            body = (f'<h1>{esc(name)} — contracts awarded'
                    + (f' (page {p+1} of {npages})' if npages > 1 and p else '') + '</h1>'
                    f'<p class="lead">{len(items):,} contract notices worth {money(tot)} published on AusTender.</p>')
            if p == 0:
                body += BAND
                body += ((f'<p class="panel"><a href="../expiring/agency/{esc(slug)}.html">'
                          f'{esc(name)} contracts expiring in the next 12 months &rarr;</a></p>')
                         if (slug, name) in exp_by_ag and len(exp_by_ag[(slug, name)]) >= 10 else '')
                body += (('<h2>Largest suppliers</h2><ul class="list">' + "".join(
                    (f'<li><div class="row"><a class="t" href="../supplier/{esc(slug_of.get(k, ""))}.html">{esc(k)}</a>'
                     f'<span class="val">{money(v)}</span></div></li>')
                    if slug_of.get(k, "") in SUP_KEEP else
                    (f'<li><div class="row"><span>{esc(k)}</span><span class="val">{money(v)}</span></div></li>')
                    for k, v in top) + '</ul>') if top else '')
            body += (f'<h2>Contracts</h2><ul class="list">'
                     + "".join(contract_item(c, "../") for c in chunk) + '</ul>')
            if npages > 1:
                prev = f'{slug}.html' if p == 1 else f'{slug}-{p}.html'
                body += ('<div class="pager">'
                         + (f'<a href="{prev}">Previous</a>' if p else '')
                         + (f'<a href="{slug}-{p+2}.html">Next</a>' if p + 1 < npages else '')
                         + '</div>')
            write(OUT / "agency" / fn,
                  f"{name} contracts awarded" + (f" (page {p+1})" if p else "") + f" — {SITE}",
                  f"Contract notices published by {name}: {len(items)} contracts, {money(tot)} total value."
                  + (f" Page {p+1} of {npages}." if npages > 1 and p else ""),
                  body, "../", f"{BASE_URL}/agency/{fn}")
            if p:
                extra_urls.append(f"/agency/{fn}")

    for slug, items in su.items():
        if slug not in SUP_KEEP:
            continue
        # One company can be spelled several ways across notices; show the most
        # common spelling and keep every contract on one page.
        name = Counter(x["supplier"] for x in items).most_common(1)[0][0]
        tot = sum(x["value"] or 0 for x in items)
        body = (f'<h1>{esc(name)} — Australian Government contracts won</h1>'
                f'<p class="lead">{len(items):,} Commonwealth contract notices, {money(tot)} of work.</p>'
                + BAND
                + f'<ul class="list">' + "".join(contract_item(c, "../") for c in items[:100]) + '</ul>')
        write(OUT / "supplier" / f"{slug}.html", f"{name} — government contracts won — {SITE}",
              f"{name} has {len(items)} Australian Government contract awards worth {money(tot)}.", body, "../",
              f"{BASE_URL}/supplier/{slug}.html")

    # A retired UNSPSC code can resolve to the same parent title as another
    # code (81111000 falls back to "Computer services", which is also
    # 81110000's own title). Two pages with one title compete with each other,
    # so the colliding one carries its code.
    cat_name_count = Counter(nm for (_cd, nm) in ca)

    def cat_disp(code: str, nm):
        return f"{nm} (UNSPSC {code})" if cat_name_count[nm] > 1 else nm

    for (code, name), items in ca.items():
        tot = sum(x["value"] or 0 for x in items)
        npages = max(1, (len(items) + PER_CA - 1) // PER_CA)
        disp = cat_disp(code, name)
        for p in range(npages):
            chunk = items[p * PER_CA:(p + 1) * PER_CA]
            fn = f"{code}.html" if p == 0 else f"{code}-{p+1}.html"
            body = (f'<h1>{esc(disp)} — government contracts awarded'
                    + (f' (page {p+1} of {npages})' if npages > 1 and p else '') + '</h1>'
                    f'<p class="lead">{len(items):,} contracts, {money(tot)} total, newest first.</p>'
                    + (BAND if p == 0 else '')
                    + (trades_module.category_panel(name, "../") if p == 0 else '')
                    + f'<ul class="list">' + "".join(contract_item(c, "../") for c in chunk) + '</ul>')
            if npages > 1:
                prev = f'{code}.html' if p == 1 else f'{code}-{p}.html'
                body += ('<div class="pager">'
                         + (f'<a href="{prev}">Previous</a>' if p else '')
                         + (f'<a href="{code}-{p+2}.html">Next</a>' if p + 1 < npages else '')
                         + '</div>')
            write(OUT / "category" / fn,
                  f"{disp} contracts" + (f" (page {p+1})" if p else "") + f" — Australian Government — {SITE}",
                  f"{len(items)} Australian Government contracts in {disp}, {money(tot)} total."
                  + (f" Page {p+1} of {npages}." if npages > 1 and p else ""), body, "../",
                  f"{BASE_URL}/category/{fn}")
            if p:
                extra_urls.append(f"/category/{fn}")

    # ---- index pages
    def index_page(title, lead, items, prefix, fn, extra=""):
        body = (f'<h1>{esc(title)}</h1><p class="lead">{esc(lead)}</p>' + BAND + extra + '<ul class="list">' +
                "".join(f'<li><div class="row"><a class="t" href="{prefix}/{esc(sl)}.html">{esc(nm)}</a>'
                        f'<span class="val">{cnt}</span></div></li>' for sl, nm, cnt in items) + '</ul>')
        write(OUT / fn, f"{title} — {SITE}", lead, body, "", f"{BASE_URL}/{fn}")

    index_page("Agencies", "Every Commonwealth entity that has published a contract notice.",
               sorted([(s, n, len(v)) for (s, n), v in ag.items()], key=lambda t: -t[2]), "agency", "agencies.html")
    index_page("Suppliers", "Every company that has won a Commonwealth contract in this database.",
               sorted([(s, Counter(x["supplier"] for x in v).most_common(1)[0][0], len(v))
                       for s, v in su.items() if s in SUP_KEEP], key=lambda t: -t[2]), "supplier", "suppliers.html")
    index_page("Categories", "Contract notices by UNSPSC category.",
               sorted([(s, cat_disp(s, n), len(v)) for (s, n), v in ca.items()], key=lambda t: -t[2]), "category", "categories.html",
               extra=trades_module.links_panel(""))

    # ---- about
    body = ("""<h1>About Tender Alarm</h1>
<p class="lead">A free, searchable record of what the Australian Government buys, from whom, and for how much.</p>
<div class="panel"><p>Every contract notice published on AusTender is collected daily and turned into a page you can
find in a search engine: the agency, the supplier, the value, the category and the dates.</p>
<p>If you sell to government, the fastest way to understand a buyer is to look at what they already buy — and who
they buy it from. If you are a supplier, this is your public record.</p></div>
<h2>Where the data comes from</h2>
<p>AusTender's Open Contracting Data Standard API (api.tenders.gov.au), published by the Department of Finance under
CC-BY 3.0 AU. Records are shown as published; mistakes in the source are mistakes here.</p>
<p>Category names are the UNSPSC&reg; titles for the eight-digit code AusTender attaches to each notice
(UNSPSC is a registered trademark of the United Nations Development Programme).</p>
<p>Two views are published: contracts awarded (by publication date) and contracts expiring in the next twelve months
(by contract end date), so you can see both what an agency buys and when that work has to be re-awarded.</p>
<p>Tender Alarm is independent and not affiliated with the Australian Government.</p>
<h2>Cookies and counting</h2>
<p>No cookies, no advertising, no personal data. Two anonymous things are counted with a free hit
counter: whether a hub page was opened, and whether a Gumroad button was clicked (so the numbers
can be checked against the store). Nothing about you is stored or passed on.</p>
<h2>Alerts</h2>
<p>Start with the <a href="calendar.html">free Re-tender Calendar</a> — the largest contracts ending in the next
90 days, as a PDF. Paid daily email alerts (new tenders matched to your trade, state and keywords) are coming.
Until then, the contract list is free and unlimited.</p>\n<script type="application/ld+json">{"@context":"https://schema.org","@type":"Dataset","name":"Australian Government contract awards (AusTender OCDS)","description":"Australian Government contract notices published on AusTender in 2026: agency, supplier, value, category, dates, contract period and procurement method, with a page for every notice, agency, supplier, category and contract expiring in the next 12 months.","url":"https://caseone115.github.io/tender-alarm/about.html","license":"https://creativecommons.org/licenses/by/3.0/au/","isAccessibleForFree":true,"creator":{"@type":"Organization","name":"Tender Alarm","url":"https://caseone115.github.io/tender-alarm/"},"isBasedOn":"https://api.tenders.gov.au/ocds/","spatialCoverage":{"@type":"Country","name":"Australia"},"temporalCoverage":"2026-01-01/2026-12-31","keywords":["AusTender","government tenders","Australian Government contracts","procurement","contract awards"],"distribution":[{"@type":"DataDownload","encodingFormat":"application/xml","contentUrl":"https://caseone115.github.io/tender-alarm/sitemap.xml"}]}</script>""")
    write(OUT / "about.html", f"About — {SITE}", "How Tender Alarm collects AusTender contract data, and its licence.", body, "", f"{BASE_URL}/about.html")

    # ---- free calendar landing page (lead magnet)
    try:
        q90 = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(value),0) FROM expiring "
            "WHERE end_date >= date('now') AND end_date <= date('now','+90 days')").fetchone()
    except sqlite3.OperationalError:
        q90 = (0, 0)
    n90, v90 = q90[0], q90[1]
    body = (f'<h1>Free: the Re-tender Calendar</h1>'
            f'<p class="lead">The {min(150, n90):,} largest Australian Government contracts that reach their '
            f'end date in the next 90 days — {n90:,} contracts, {money(v90)} of work about to come back to market. '
            f'A free PDF, no cost, instant download.</p>'
            f'<p><a class="cta free" href="https://teeterbot.gumroad.com/l/retender-calendar">'
            f'<strong>Download the free Re-tender Calendar (PDF)</strong> &mdash; A$0, we email you the file &rarr;</a></p>'
            f'<div class="panel"><h2>What is in it</h2><ul class="list">'
            f'<li>Why a contract end date is a better lead than a tender advertisement</li>'
            f'<li>Where the money is: the biggest categories ending in the next 90 days</li>'
            f'<li>The 150 largest contracts ending soon — end date, agency, scope, value, incumbent supplier</li>'
            f'<li>What to do with a contract that ends soon: check the scope, the incumbent, the buying route</li>'
            f'</ul></div>'
            f'<p>Want the whole list without a download? Every contract expiring in the next 12 months is on '
            f'the site, free: <a href="expiring.html">contracts expiring soon</a>, by month, category and agency. '
            f'New to this? Read <a href="guides/contracts-expiring-soon.html">how to work backwards from an end date</a>.</p>'
            f'<p class="meta">Built from AusTender contract notices (Department of Finance, CC-BY 3.0 AU). '
            f'Your email is used to send the file and nothing else — unsubscribe any time.</p>')
    write(OUT / "calendar.html", f"Free Re-tender Calendar — Australian Government contracts ending in the next 90 days — {SITE}",
          f"Free PDF: the largest Australian Government contracts reaching their end date in the next 90 days, "
          f"with agency, scope, value and incumbent supplier.", body, "", f"{BASE_URL}/calendar.html")

    # ---- search.js (client-side filter of the visible page)
    (OUT / "search.js").write_text("""
const q=document.getElementById('q'),list=document.getElementById('list');
if(q&&list){const items=[...list.querySelectorAll('li')];
q.addEventListener('input',()=>{const v=q.value.toLowerCase().trim();
for(const it of items){it.style.display=(!v||it.textContent.toLowerCase().includes(v))?'':'none';}});}
""")
    # ---- guides
    for path, title, desc in guide_module.GUIDES:
        body = guide_module.SHELL.format(title=esc(title), desc=esc(desc),
                                         body=BAND + guide_module.BODIES[path])
        out = OUT / path
        write(out, f"{title} — {SITE}", desc, body, "../", f"{BASE_URL}/{path}")
    (OUT / "guides").mkdir(exist_ok=True)
    write(OUT / "guides" / "index.html", f"Guides — {SITE}", "Practical guides to finding and winning Australian Government work.",
          '<h1>Guides</h1><p class="lead">How government buying works, and how to use the public record to aim.</p>' + BAND + '<ul class="list">' +
          "".join(f'<li><a class="t" href="{p.split("/")[-1]}">{esc(t)}</a><div class="meta">{esc(d)}</div></li>'
                  for p, t, d in guide_module.GUIDES)
          + '</ul>'
          + '<p class="panel">Looking for work in your trade? '
            '<a href="../trades.html">Government contracts by trade</a> &mdash; cleaning, IT, security, building '
            'maintenance, catering and more.</p>', "../", f"{BASE_URL}/guides/")

    # ---- trade landing pages (cleaning, IT, security, ... - plain trade names)
    trade_urls = trades_module.build(con, OUT, write, BAND, BASE_URL)

    # ---- open tenders (only once atm.py has captured the live list)
    tender_urls: list[str] = []
    atms_file = ROOT / "data" / "atms.json"
    if atms_file.exists():
        import sitegen_tenders
        tender_urls = sitegen_tenders.build(OUT, json.loads(atms_file.read_text(encoding="utf-8")),
                                            rows, write, BAND, BASE_URL)

    # ---- sitemap + robots
    # Sitemaps are split by page type, not just by size: the ~4k hub pages
    # (index, guides, agencies, categories, expiring) sit in one small file a
    # crawler can take in whole, the supplier pages in another, and the 54k
    # notice pages in 45,000-URL chunks. A sitemap holds at most 50,000 URLs.
    hub_urls = ["/"] + ["/about.html", "/calendar.html", "/agencies.html", "/suppliers.html",
                        "/categories.html", "/guides/"]
    hub_urls += ["/" + p for p, _, _ in guide_module.GUIDES]
    hub_urls += [f"/agency/{s}.html" for (s, _) in ag]
    hub_urls += [f"/category/{s}.html" for (s, _) in ca]
    hub_urls += [f"/page-{i}.html" for i in range(2, pages + 1)]
    hub_urls += exp_urls
    hub_urls += extra_urls
    hub_urls += trade_urls
    sup_urls = [f"/supplier/{s}.html" for s in su if s in SUP_KEEP]
    today = date.today().isoformat()

    con_urls = []
    con_lastmod = {}
    for c in rows:
        u = f"/contracts/{c['slug']}.html"
        con_urls.append(u)
        # Truthful lastmod: a notice page's content is the award as published,
        # so its date is the publication date. Claiming the build date for all
        # 54,613 pages (as before) would make lastmod useless to a crawler.
        pub = (c["published"] or "")[:10]
        con_lastmod[u] = pub if len(pub) == 10 and pub[4] == "-" else today

    def write_sitemap(name: str, us: list):
        sm = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u in us:
            loc, lm = u if isinstance(u, tuple) else (u, today)
            sm.append(f"<url><loc>{BASE_URL}{loc}</loc><lastmod>{lm}</lastmod></url>")
        sm.append("</urlset>")
        (OUT / name).write_text("\n".join(sm))

    CHUNK = 45000
    parts = []
    for n, chunk in enumerate([con_urls[i:i + CHUNK] for i in range(0, len(con_urls), CHUNK)] or [[]], 1):
        name = "sitemap-contracts.xml" if len(con_urls) <= CHUNK else f"sitemap-contracts-{n}.xml"
        write_sitemap(name, [(u, con_lastmod[u]) for u in chunk])
        parts.append(name)
    write_sitemap("sitemap-suppliers.xml", sup_urls)
    parts.append("sitemap-suppliers.xml")
    if tender_urls:
        write_sitemap("sitemap-tenders.xml", tender_urls)
        parts.append("sitemap-tenders.xml")
    write_sitemap("sitemap-hubs.xml", hub_urls)
    parts.append("sitemap-hubs.xml")
    idx = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for name in parts:
        idx.append(f"<sitemap><loc>{BASE_URL}/{name}</loc><lastmod>{today}</lastmod></sitemap>")
    idx.append("</sitemapindex>")
    (OUT / "sitemap.xml").write_text("\n".join(idx))
    urls = con_urls + sup_urls + hub_urls + tender_urls
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n")
    (OUT / ".nojekyll").write_text("")
    # IndexNow key file — sitegen wipes docs/, so it must be rewritten here or
    # the key location 404s between a deploy and the next indexnow.py run.
    (OUT / "8f3c1d7a4b2e4f90a6c5d3e1b7f29a41.txt").write_text("8f3c1d7a4b2e4f90a6c5d3e1b7f29a41")

    print(f"pages: {len(urls)} urls; contracts {len(rows)}; agencies {len(ag)}; suppliers {len(su)}; categories {len(ca)}"
          + (f"; open-tender urls {len(tender_urls)}" if tender_urls else ""))


if __name__ == "__main__":
    main()
