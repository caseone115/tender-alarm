#!/usr/bin/env python3
"""Static site generator for Tender Alarm.

Reads data/tenders.db (AusTender OCDS contract awards) and writes a static
site into docs/ for GitHub Pages. No dependencies.

AusTender data is (c) Commonwealth of Australia, CC-BY 3.0 AU.
"""
from __future__ import annotations
import html, json, shutil, sqlite3
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path
import guides as guide_module

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "tenders.db"
OUT = ROOT / "docs"
SITE = "Tender Alarm"
BASE_URL = "https://caseone115.github.io/tender-alarm"
ATTRIB = ("Data: AusTender contract notices, Department of Finance, "
          "CC-BY 3.0 AU. Not affiliated with the Australian Government.")

CSS = """
:root{--bg:#0d1117;--panel:#161b22;--line:#26303d;--ink:#e6edf3;--mut:#9aa7b4;--dim:#6e7b8a;--brand:#3fb950;--brand2:#2f81f7;--warn:#d29922}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif}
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
input.search{width:100%;padding:11px 14px;border-radius:10px;border:1px solid var(--line);background:#0b0f14;color:var(--ink);font-size:15px;margin:6px 0 14px}
.pager{display:flex;gap:10px;justify-content:center;margin:22px 0}
.pager a,.pager span{padding:8px 14px;border:1px solid var(--line);border-radius:8px;color:var(--mut);font-size:14px}
.cta{display:block;background:linear-gradient(135deg,#10261a,#0e1b2b);border:1px solid #24422e;border-radius:12px;padding:16px;margin:18px 0;color:var(--ink)}
.cta strong{color:#8ff0a4}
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
<style>{css}</style></head><body>
<header><div class="wrap"><div class="logo">Tender<span>Alarm</span></div>
<nav><a href="{root}index.html">Latest</a><a href="{root}categories.html">Categories</a><a href="{root}agencies.html">Agencies</a><a href="{root}suppliers.html">Suppliers</a><a href="{root}guides/index.html">Guides</a><a href="{root}about.html">About</a></nav>
</div></header>
<main class="wrap">{body}</main>
<a class="cta" style="max-width:1000px;margin:26px auto 0;width:auto;" href="https://teeterbot.gumroad.com/l/tender-bid-kit">
<strong>Bidding for one of these?</strong> The Government Tender Bid Kit — the plain-English guide, the bid/no-bid scorer, a response outline in the order panels expect, and the compliance checklist. <strong>A$39</strong> &rarr;</a>
<footer><div>{attrib}</div></footer>
</body></html>"""


def esc(s):
    return html.escape(s or "", quote=True)


def money(v):
    if v is None:
        return "-"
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
    path.write_text(PAGE.format(title=esc(title), desc=esc(desc), body=body, css=CSS,
                                attrib=ATTRIB, root=root, canon=canon), encoding="utf-8")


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


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("SELECT * FROM contracts ORDER BY published DESC, value DESC")]
    for r in rows:
        r["slug"] = (r["cn_id"] or r["ocid"]).replace("/", "-")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    # ---- index (paginated)
    per = 40
    pages = max(1, (len(rows) + per - 1) // per)
    for p in range(pages):
        chunk = rows[p * per:(p + 1) * per]
        items = "".join(contract_item(c, "../") for c in chunk)
        body = (f'<h1>Australian Government contracts, awarded</h1>'
                f'<p class="lead">Every contract notice published by the Commonwealth, newest first — '
                f'{len(rows):,} contracts in the database. Who bought what, from whom, for how much.</p>'
                f'<input class="search" id="q" placeholder="Search agency, supplier, title or category...">'
                f'<ul class="list" id="list">{items}</ul>'
                f'<div class="pager">' + (f'<a href="page-{p}.html">Previous</a>' if p else '') +
                (f'<a href="page-{p+2}.html">Next</a>' if p + 1 < pages else '') + '</div>'
                f'<script src="search.js"></script>')
        name = "index.html" if p == 0 else f"page-{p+1}.html"
        write(OUT / name, f"{SITE} — Australian Government contract awards" + (f" (page {p+1})" if p else ""),
              "Searchable list of Australian Government contract awards from AusTender: agency, supplier, value and date.",
              body, "", f"{BASE_URL}/" if p == 0 else f"{BASE_URL}/{name}")

    # ---- per contract
    for c in rows:
        rel = "../"
        kv = [
            ("Agency", f'<a href="{rel}agency/{esc(c["agency_slug"])}.html">{esc(c["agency"])}</a>' if c["agency_slug"] else "-"),
            ("Supplier", f'<a href="{rel}supplier/{esc(c["supplier_slug"])}.html">{esc(c["supplier"])}</a>' if c["supplier_slug"] else "-"),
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
        body = (f'<h1>{esc(c["title"])}</h1>'
                f'<p class="lead">{esc(c["description"]) or "Contract notice published on AusTender."}</p>'
                f'<div class="panel"><table class="kv">{table}</table></div>'
                f'<p class="meta">Figures are as published by the procuring entity. '
                f'<a href="{rel}index.html">Back to the latest contracts</a>.</p>')
        write(OUT / "contracts" / f'{c["slug"]}.html', f'{c["title"]} — {c["agency"]} — {money(c["value"])}',
              f'Australian Government contract: {c["agency"]} awarded {c["title"]} to {c["supplier"] or "a supplier"} for {money(c["value"])}.',
              body, rel, f"{BASE_URL}/contracts/{c['slug']}.html")

    # ---- aggregations
    ag = defaultdict(list); su = defaultdict(list); ca = defaultdict(list); st = defaultdict(list)
    for c in rows:
        if c["agency_slug"]: ag[(c["agency_slug"], c["agency"])].append(c)
        if c["supplier_slug"]: su[(c["supplier_slug"], c["supplier"])].append(c)
        if c["category_code"]: ca[(c["category_code"], c["category"])].append(c)
        if c["state"]: st[(c["state"], c["state"])].append(c)

    for (slug, name), items in ag.items():
        tot = sum(x["value"] or 0 for x in items)
        sup = defaultdict(float); slug_of = {}
        for x in items:
            if x["supplier"]:
                sup[x["supplier"]] += x["value"] or 0
                slug_of[x["supplier"]] = x["supplier_slug"]
        top = sorted(sup.items(), key=lambda t: -t[1])[:8]
        body = (f'<h1>{esc(name)} — contracts awarded</h1>'
                f'<p class="lead">{len(items)} contract notices worth {money(tot)} published on AusTender.</p>'
                + (('<h2>Largest suppliers</h2><ul class="list">' + "".join(
                    f'<li><div class="row"><a class="t" href="../supplier/{esc(slug_of.get(k, ""))}.html">{esc(k)}</a><span class="val">{money(v)}</span></div></li>'
                    for k, v in top) + '</ul>') if top else '')
                + f'<h2>Contracts</h2><ul class="list">' + "".join(contract_item(c, "../") for c in items[:60]) + '</ul>')
        write(OUT / "agency" / f"{slug}.html", f"{name} contracts awarded — {SITE}",
              f"Contract notices published by {name}: {len(items)} contracts, {money(tot)} total value.", body, "../",
              f"{BASE_URL}/agency/{slug}.html")

    for (slug, name), items in su.items():
        tot = sum(x["value"] or 0 for x in items)
        body = (f'<h1>{esc(name)} — Australian Government contracts won</h1>'
                f'<p class="lead">{len(items)} Commonwealth contract notices, {money(tot)} of work.</p>'
                f'<ul class="list">' + "".join(contract_item(c, "../") for c in items[:60]) + '</ul>')
        write(OUT / "supplier" / f"{slug}.html", f"{name} — government contracts won — {SITE}",
              f"{name} has {len(items)} Australian Government contract awards worth {money(tot)}.", body, "../",
              f"{BASE_URL}/supplier/{slug}.html")

    for (code, name), items in ca.items():
        tot = sum(x["value"] or 0 for x in items)
        body = (f'<h1>{esc(name)} — government contracts awarded</h1>'
                f'<p class="lead">{len(items)} contracts, {money(tot)} total, newest first.</p>'
                f'<ul class="list">' + "".join(contract_item(c, "../") for c in items[:80]) + '</ul>')
        write(OUT / "category" / f"{code}.html", f"{name} contracts — Australian Government — {SITE}",
              f"{len(items)} Australian Government contracts in {name}, {money(tot)} total.", body, "../",
              f"{BASE_URL}/category/{code}.html")

    # ---- index pages
    def index_page(title, lead, items, prefix, fn):
        body = (f'<h1>{esc(title)}</h1><p class="lead">{esc(lead)}</p><ul class="list">' +
                "".join(f'<li><div class="row"><a class="t" href="{prefix}/{esc(sl)}.html">{esc(nm)}</a>'
                        f'<span class="val">{cnt}</span></div></li>' for sl, nm, cnt in items) + '</ul>')
        write(OUT / fn, f"{title} — {SITE}", lead, body, "", f"{BASE_URL}/{fn}")

    index_page("Agencies", "Every Commonwealth entity that has published a contract notice.",
               sorted([(s, n, len(v)) for (s, n), v in ag.items()], key=lambda t: -t[2]), "agency", "agencies.html")
    index_page("Suppliers", "Every company that has won a Commonwealth contract in this database.",
               sorted([(s, n, len(v)) for (s, n), v in su.items()], key=lambda t: -t[2]), "supplier", "suppliers.html")
    index_page("Categories", "Contract notices by UNSPSC category.",
               sorted([(s, n, len(v)) for (s, n), v in ca.items()], key=lambda t: -t[2]), "category", "categories.html")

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
<p>Tender Alarm is independent and not affiliated with the Australian Government.</p>
<h2>Alerts</h2>
<p>Paid daily email alerts — new tenders matched to your trade, state and keywords — are coming. Until then, the
contract list is free and unlimited.</p>""")
    write(OUT / "about.html", f"About — {SITE}", "How Tender Alarm collects AusTender contract data, and its licence.", body, "", f"{BASE_URL}/about.html")

    # ---- search.js (client-side filter of the visible page)
    (OUT / "search.js").write_text("""
const q=document.getElementById('q'),list=document.getElementById('list');
if(q&&list){const items=[...list.querySelectorAll('li')];
q.addEventListener('input',()=>{const v=q.value.toLowerCase().trim();
for(const it of items){it.style.display=(!v||it.textContent.toLowerCase().includes(v))?'':'none';}});}
""")
    # ---- guides
    for path, title, desc in guide_module.GUIDES:
        body = guide_module.SHELL.format(title=esc(title), desc=esc(desc), body=guide_module.BODIES[path])
        out = OUT / path
        write(out, f"{title} — {SITE}", desc, body, "../", f"{BASE_URL}/{path}")
    (OUT / "guides").mkdir(exist_ok=True)
    write(OUT / "guides" / "index.html", f"Guides — {SITE}", "Practical guides to finding and winning Australian Government work.",
          '<h1>Guides</h1><p class="lead">How government buying works, and how to use the public record to aim.</p><ul class="list">' +
          "".join(f'<li><a class="t" href="{p.split("/")[-1]}">{esc(t)}</a><div class="meta">{esc(d)}</div></li>'
                  for p, t, d in guide_module.GUIDES) + '</ul>', "../", f"{BASE_URL}/guides/")

    # ---- sitemap + robots
    urls = ["/"] + ["/about.html", "/agencies.html", "/suppliers.html", "/categories.html", "/guides/"]
    urls += ["/" + p for p, _, _ in guide_module.GUIDES]
    urls += [f"/contracts/{c['slug']}.html" for c in rows]
    urls += [f"/agency/{s}.html" for (s, _) in ag]
    urls += [f"/supplier/{s}.html" for (s, _) in su]
    urls += [f"/category/{s}.html" for (s, _) in ca]
    urls += [f"/page-{i}.html" for i in range(2, pages + 1)]
    today = date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"<url><loc>{BASE_URL}{u}</loc><lastmod>{today}</lastmod></url>")
    sm.append("</urlset>")
    (OUT / "sitemap.xml").write_text("\n".join(sm))
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n")
    (OUT / ".nojekyll").write_text("")

    print(f"pages: {len(urls)} urls; contracts {len(rows)}; agencies {len(ag)}; suppliers {len(su)}; categories {len(ca)}")


if __name__ == "__main__":
    main()
