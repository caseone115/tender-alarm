#!/usr/bin/env python3
"""Open-tender pages ("what can I bid on") for Tender Alarm.

Input is data/atms.json, written by atm.py from AusTender's public ATM listing
(https://www.tenders.gov.au/atm) and its current-ATM RSS feed. The OCDS API
carries contract *awards* only, so these pages are the other half of the site:

  /tenders/                      every open approach-to-market, soonest close first
  /tenders/closing-soon.html     what closes in the next 7 days
  /tenders/agency/<slug>.html    open tenders by buying agency
  /tenders/category/<slug>.html  open tenders by category
  /tenders/categories.html       index of those
  /tenders/agencies.html         index of those
  /tenders/t/<slug>.html         one page per open opportunity

Every tender page cross-links into the award records (recent contracts in the
same category, and the expiring hub), which is the part of the site a search
engine already understands.

The list is captured at one moment: atm.py writes fetched_at and the hub says
so, because an open tender that has closed is worse than no page at all.
"""
from __future__ import annotations
from collections import defaultdict, Counter
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import unspsc

ACT = ZoneInfo("Australia/Canberra")
PER_HUB = 50

# Refreshes the "closes in N days" wording in the reader's browser so a page
# stays truthful between daily rebuilds. Server-rendered text is the fallback.
DAYJS = """<script>(function(){
function actDate(){var p=new Intl.DateTimeFormat('en-CA',{timeZone:'Australia/Canberra',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
return new Date(p+'T00:00:00');}
var now=actDate();
function word(s){var c=new Date(s.slice(0,10)+'T00:00:00'),d=Math.round((c-now)/86400000);
return d<0?'Closed':d===0?'Closes today':d===1?'Closes tomorrow':'Closes in '+d+' days';}
document.querySelectorAll('[data-close]').forEach(function(e){e.textContent=word(e.getAttribute('data-close'));});})()</script>"""


def esc(s):
    import html
    return html.escape(s or "", quote=True)


def slugify(s: str) -> str:
    import re
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return re.sub(r"-+", "-", s)[:70] or "tender"


def parse_dt(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(ACT)
    except Exception:
        return None


def close_label(dt) -> str:
    """25 Jun 2026, 2:00 pm ACT"""
    if not dt:
        return "not published"
    t = dt.strftime("%I:%M %p").lstrip("0").lower()
    return f"{dt.strftime('%d %b %Y')}, {t} ACT"


def stamp(dt) -> str:
    """30 Dec 2026, 1:52 am ACT — month never lower-cased."""
    if not dt:
        return "date unknown"
    s = dt.strftime("%d %b %Y, %-I:%M %p")
    return s[:-2] + s[-2:].lower() + " ACT"


def days_word(dt, today: date) -> str:
    if not dt:
        return "Close date not published"
    n = (dt.date() - today).days
    if n < 0:
        return "Closed"
    if n == 0:
        return "Closes today"
    if n == 1:
        return "Closes tomorrow"
    return f"Closes in {n} days"


def status_span(iso, today) -> str:
    if not iso:
        return '<span class="tag">close date not published</span>'
    dt = parse_dt(iso)
    if not dt:
        return '<span class="tag">close date not published</span>'
    n = (dt.date() - today).days
    cls = "tag hot" if n <= 6 else "tag"
    return f'<span class="{cls}" data-close="{esc(iso)}">{esc(days_word(dt, today))}</span>'


def short(s: str, n: int = 220) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def build_category_index(rows):
    """UNSPSC title (lower) -> 8-digit code present in the award table.

    AusTender's ATM listing publishes the category as a title (e.g. "Management
    advisory services"), not a code, so match it against the award categories
    the site already has pages for. Family codes (ending 0000) win over the
    longer segment names that can share a word.
    """
    have = {r["category_code"] for r in rows if r.get("category_code")}
    by_title = {}
    titles = unspsc.load()
    for code, title in titles.items():
        if code not in have:
            continue
        key = (title or "").strip().lower()
        if not key:
            continue
        # prefer family level (…0000), then segment (…000000), then the rest
        rank = 0 if code.endswith("0000") and not code.endswith("000000") else (
            1 if code.endswith("000000") else 2)
        cur = by_title.get(key)
        if cur is None or rank < cur[0]:
            by_title[key] = (rank, code)
    return {k: v[1] for k, v in by_title.items()}


def build(out: Path, payload: dict, rows: list, write, band: str, base_url: str) -> list:
    """Write the /tenders section. Returns the sitemap URLs it created."""
    atms = [a for a in payload.get("atms", []) if a.get("uuid")]
    today = datetime.now(ACT).date()

    # A tender whose close date has passed is not an open tender. Drop it
    # rather than publish a stale invitation (rebuilds run daily).
    live, undated = [], []
    for a in atms:
        dt = parse_dt(a.get("close_at"))
        if dt and dt.date() < today:
            continue
        (live if dt else undated).append(a)
    live.sort(key=lambda a: (parse_dt(a.get("close_at")) or datetime.max.replace(tzinfo=ACT), a.get("title", "")))
    items = live + undated

    cat_map = build_category_index(rows)
    by_code = defaultdict(list)
    for r in rows:
        if r.get("category_code"):
            by_code[r["category_code"]].append(r)
    # Award-agency page slugs come from the database, not from a guess: the
    # site's agency slugs are not always what slugify(name) would produce, and
    # a link to a page that does not exist is worse than plain text.
    ag_award = {}
    for r in rows:
        if r.get("agency") and r.get("agency_slug"):
            ag_award.setdefault(r["agency"].strip().lower(), r["agency_slug"])

    def slug_map(names):
        used, out = set(), {}
        for nm in sorted(names):
            s = slugify(nm)
            if s in used:
                n = 2
                while f"{s}-{n}" in used:
                    n += 1
                s = f"{s}-{n}"
            used.add(s)
            out[nm] = s
        return out

    ag_slugs = slug_map({a["agency"] for a in items if a.get("agency")})
    cat_slugs = slug_map({a["category"] for a in items if a.get("category")})

    fetched = parse_dt(payload.get("fetched_at"))
    captured = stamp(fetched)
    urls: list[str] = []

    def tender_slug(a):
        return f'{slugify(a.get("title", ""))[:52]}-{a["uuid"][:8]}'

    # Titles and descriptions are built once up front so duplicates can be
    # detected and disambiguated (two notices can share a title, agency and
    # close date).
    def base_title(a):
        cdt = parse_dt(a.get("close_at"))
        return (f'{a.get("title")} — open tender — {a.get("agency") or "Australian Government"}'
                + (f' — closes {cdt.strftime("%d %b %Y")}' if cdt else ""))

    tcount = Counter(base_title(a) for a in items)

    def base_desc(a):
        cdt = parse_dt(a.get("close_at"))
        return (f'Australian Government tender open now: {short(a.get("title"), 90)}'
                + (f' by {a.get("agency")}' if a.get("agency") else "")
                + (f', closes {close_label(cdt)}' if cdt else "")
                + (f'. Category: {a.get("category")}.' if a.get("category") else "."))

    dcount = Counter(base_desc(a) for a in items)

    # ---- one page per open opportunity
    for a in items:
        slug = tender_slug(a)
        rel = "../../"
        dt = parse_dt(a.get("close_at"))
        pub = parse_dt(a.get("published"))
        upd = parse_dt(a.get("last_updated"))
        code = cat_map.get((a.get("category") or "").strip().lower())
        kv = [
            ("ATM ID", esc(a.get("atm_id")) or "-"),
            ("Agency", esc(a.get("agency")) or "-"),
            ("Category", esc(a.get("category")) or "-"),
            ("Closes", ((esc(close_label(dt)) + " " + status_span(a.get("close_at"), today)) if dt
                        else "not published in the listing - see the notice")),
            ("Published", esc(pub.strftime("%d %b %Y")) if pub else "-"),
            ("Updated", esc(upd.strftime("%d %b %Y")) if upd else "-"),
            ("Official notice", f'<a href="{esc(a.get("notice_url"))}" rel="nofollow">'
                                f'AusTender ATM {esc(a.get("atm_id") or a["uuid"][:8])} &rarr;</a>'),
        ]
        table = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in kv)
        desc = (a.get("description") or "").strip()
        lead = f'<p class="lead">{esc(short(desc, 420))}</p>' if desc and desc.lower() != (a.get("title") or "").strip().lower() else ""

        # The other half of the record: what this buyer has been awarding in
        # the same category, newest first, plus the expiring contracts view.
        related = ""
        if code and len(by_code[code]) >= 5:
            lst = sorted(by_code[code], key=lambda r: (r.get("published") or ""), reverse=True)[:5]
            if lst:
                lis = "".join(
                    f'<li><div class="row"><a class="t" href="{rel}contracts/{esc((r.get("cn_id") or r.get("ocid")).replace("/", "-"))}.html">'
                    f'{esc(r.get("title"))}</a><span class="val">{_money(r.get("value"))}</span></div>'
                    f'<div class="meta">{esc(r.get("agency"))} &rarr; {esc(r.get("supplier") or "supplier not published")}'
                    f' &middot; {esc((r.get("published") or "")[:10])}</div></li>' for r in lst)
                related = (f'<div class="panel"><h2>Recent awards in {esc(a.get("category"))}</h2>'
                           f'<ul class="list">{lis}</ul>'
                           f'<p class="meta"><a href="{rel}category/{esc(code)}.html">All '
                           f'{len(by_code[code]):,} {esc(a.get("category"))} contracts awarded</a> '
                           f'&middot; <a href="{rel}expiring.html">contracts expiring soon</a></p></div>')
        if a.get("agency"):
            asl = ag_award.get(a["agency"].strip().lower())
            related += (f'<p class="meta">Buying agency: {esc(a.get("agency"))} &middot; '
                        f'<a href="../agency/{esc(ag_slugs[a["agency"]])}.html">all open {esc(a.get("agency"))} tenders</a>'
                        + (f' &middot; <a href="{rel}agency/{esc(asl)}.html">{esc(a.get("agency"))} contracts awarded</a>'
                           if asl else "")
                        + '</p>')

        # The closing date is the decision-driving fact, so it sits directly
        # under the headline as a tag as well as in the table below.
        hot = "tag hot" if (dt and (dt.date() - today).days <= 7) else "tag"
        stamps = '<p>'
        stamps += (f'<span class="{hot}">Closes {esc(close_label(dt))}</span>' if dt
                   else '<span class="tag">Close date not published</span>')
        if dt:
            stamps += " " + status_span(a.get("close_at"), today)
        if a.get("category"):
            stamps += f' <span class="tag">{esc(a.get("category"))}</span>'
        if a.get("agency"):
            stamps += f' <span class="tag">{esc(a.get("agency"))}</span>'
        stamps += '</p>'

        body = (f'<h1>{esc(a.get("title"))}</h1>' + stamps + lead
                + f'<div class="panel"><table class="kv">{table}</table></div>'
                + band
                + f'<p class="meta">Open tender as published on AusTender, captured {esc(captured)}. '
                f'Always confirm the closing time and the full conditions on the official notice.</p>'
                + related
                + f'<p class="meta"><a href="{rel}guides/what-is-an-approach-to-market.html">What is an approach to market?</a> '
                f'&middot; <a href="../index.html">all open tenders</a> &middot; <a href="{rel}index.html">latest contract awards</a></p>'
                + DAYJS)
        # An absolute close date in the title rather than "closes in 8 days":
        # the title has to still be true after the next rebuild, and
        # "tender closing 7 January 2027" is how a bidder searches.
        title = base_title(a)
        if tcount[title] > 1:
            title += f' — ATM {a.get("atm_id")}' if a.get("atm_id") else f' — {a["uuid"][:8]}'
        descr = base_desc(a)
        if dcount[descr] > 1:
            descr = descr[:-1] + f' ATM {a.get("atm_id") or a["uuid"][:8]}.'
        write(out / "tenders" / "t" / f"{slug}.html", title, descr, body, rel,
              f"{base_url}/tenders/t/{slug}.html")
        urls.append(f"/tenders/t/{slug}.html")

    # ---- agency and category views
    by_ag = defaultdict(list)
    by_cat = defaultdict(list)
    for a in items:
        if a.get("agency"):
            by_ag[a["agency"]].append(a)
        if a.get("category"):
            by_cat[a["category"]].append(a)

    def tidy(a):
        return (f'<li><div class="row"><a class="t" href="../t/{esc(tender_slug(a))}.html">'
                f'{esc(a.get("title"))}</a><span class="val">'
                f'{esc(close_label(parse_dt(a.get("close_at"))).split(",")[0])}</span></div>'
                f'<div class="meta">{esc(a.get("agency") or "agency not listed")} &middot; '
                f'{status_span(a.get("close_at"), today)}</div></li>')

    for name, group in sorted(by_ag.items()):
        sl = ag_slugs[name]
        asl = ag_award.get(name.strip().lower())
        body = (f'<h1>{esc(name)} — open tenders</h1>'
                f'<p class="lead">{len(group)} current approach-to-market '
                f'{"notice" if len(group) == 1 else "notices"} from {esc(name)}, '
                f'soonest close first. Captured {esc(captured)}.</p>'
                f'<ul class="list">{"".join(tidy(a) for a in group)}</ul>'
                f'<p class="meta"><a href="../index.html">All open tenders</a>'
                + (f' &middot; <a href="../../agency/{esc(asl)}.html">{esc(name)} contracts awarded</a>' if asl else '')
                + ' &middot; <a href="../../expiring.html">contracts expiring soon</a></p>'
                + DAYJS)
        write(out / "tenders" / "agency" / f"{sl}.html",
              f'{name} open tenders — {len(group)} current Australian Government notices — Tender Alarm',
              f'{len(group)} open Australian Government tenders from {name}, with closing dates and categories.',
              body, "../../", f"{base_url}/tenders/agency/{sl}.html")
        urls.append(f"/tenders/agency/{sl}.html")

    for name, group in sorted(by_cat.items()):
        sl = cat_slugs[name]
        code = cat_map.get(name.strip().lower())
        body = (f'<h1>{esc(name)} — open tenders</h1>'
                f'<p class="lead">{len(group)} open Australian Government '
                f'{"tender" if len(group) == 1 else "tenders"} in {esc(name)}, soonest close first. '
                f'Captured {esc(captured)}.</p>'
                f'<ul class="list">{"".join(tidy(a) for a in group)}</ul>')
        if code:
            body += (f'<p class="panel">What this category has been worth: '
                     f'<a href="../../category/{esc(code)}.html">{len(by_code[code]):,} awarded '
                     f'{esc(name)} contracts</a> on record.</p>')
        body += (f'<p class="meta"><a href="../index.html">All open tenders</a> &middot; '
                 f'<a href="../../expiring.html">contracts expiring soon</a></p>' + DAYJS)
        write(out / "tenders" / "category" / f"{sl}.html",
              f'{name} tenders open now — Australian Government — Tender Alarm',
              f'{len(group)} open Australian Government tenders in {name}, with closing dates.',
              body, "../../", f"{base_url}/tenders/category/{sl}.html")
        urls.append(f"/tenders/category/{sl}.html")

    # ---- hub, paginated
    pages = max(1, (len(items) + PER_HUB - 1) // PER_HUB)
    soon_cut = today.toordinal() + 7
    soon = [a for a in items if (parse_dt(a.get("close_at")) and parse_dt(a.get("close_at")).date().toordinal() <= soon_cut)]
    for p in range(pages):
        chunk = items[p * PER_HUB:(p + 1) * PER_HUB]
        head = (f'<h1>Australian Government tenders open now</h1>'
                f'<p class="lead">{len(items)} approach-to-market notices currently open on AusTender, '
                f'soonest close first. Every notice links to the official tender document. '
                f'List captured {esc(captured)}.</p>')
        if p == 0:
            head += band
        extra = ""
        if p == 0 and soon:
            # A day-by-day count, not a repeat of the list below: the reader
            # wants to know whether anything is urgent, then click through.
            per_day = Counter(parse_dt(a["close_at"]).date() for a in soon)
            bits = []
            for day in sorted(per_day):
                n = per_day[day]
                w = days_word(datetime(day.year, day.month, day.day, tzinfo=ACT), today).replace("Closes ", "").lower()
                cls = "tag hot" if (day - today).days <= 2 else "tag"
                bits.append(f'<span class="{cls}">{esc(w)}: {n}</span>')
            extra = ('<div class="panel"><h2>Closing in the next 7 days</h2>'
                     f'<p>{len(soon)} of these tenders close in the next week. '
                     + "".join(bits)
                     + f' <a href="closing-soon.html">See them by day &rarr;</a></p></div>')
        if p == 0:
            extra += ('<p class="panel">Browse by '
                      f'<a href="categories.html">category</a> or <a href="agencies.html">agency</a>. '
                      'Open tenders are the invitations; the record of who wins the work is in '
                      f'<a href="../index.html">contracts awarded</a> and '
                      f'<a href="../expiring.html">contracts expiring soon</a>.</p>')
        body = (head + extra
                + f'<input class="search" id="q" placeholder="Search title, agency or category...">'
                + f'<ul class="list" id="list">{"".join(tidy(a).replace("../t/", "t/") for a in chunk)}</ul>'
                + ('<div class="pager">'
                   + (f'<a href="{"index.html" if p == 1 else f"page-{p}.html"}">Previous</a>' if p else '')
                   + (f'<a href="page-{p+2}.html">Next</a>' if p + 1 < pages else '')
                   + '</div>' if pages > 1 else '')
                + '<script src="../search.js"></script>' + DAYJS)
        fn = "index.html" if p == 0 else f"page-{p+1}.html"
        write(out / "tenders" / fn,
              ("Australian Government tenders open now — closing dates, agencies, categories — Tender Alarm"
               + (f" (page {p+1})" if p else "")),
              f"{len(items)} Australian Government tenders open for bid, soonest close first, with agency, category and closing date."
              + (f" Page {p+1} of {pages}." if p else ""),
              body, "../", f"{base_url}/tenders/" if p == 0 else f"{base_url}/tenders/{fn}")
        urls.append("/tenders/" if p == 0 else f"/tenders/{fn}")

    # ---- closing-soon page (7 days, grouped by close date)
    if soon:
        groups = defaultdict(list)
        for a in soon:
            groups[parse_dt(a["close_at"]).date()].append(a)
        secs = ""
        for day in sorted(groups):
            secs += (f'<h2>{day.strftime("%A %d %B %Y")} '
                     f'<span class="tag">{days_word(datetime(day.year, day.month, day.day, tzinfo=ACT), today)}</span></h2>'
                     f'<ul class="list">{"".join(tidy(a).replace("../t/", "t/") for a in groups[day])}</ul>')
        body = (f'<h1>Australian Government tenders closing this week</h1>'
                f'<p class="lead">{len(soon)} open ' + ("tender closes" if len(soon) == 1 else "tenders close")
                + f' in the next 7 days. Captured {esc(captured)}.</p>' + band + secs
                + '<p class="meta"><a href="index.html">All open tenders</a> &middot; '
                  f'<a href="../expiring.html">contracts expiring soon</a></p>' + DAYJS)
        write(out / "tenders" / "closing-soon.html",
              "Australian Government tenders closing this week — Tender Alarm",
              f"{len(soon)} Australian Government tenders closing in the next 7 days, with close date, agency and category.",
              body, "../", f"{base_url}/tenders/closing-soon.html")
        urls.append("/tenders/closing-soon.html")

    # ---- index pages
    def index_of(title, lead, group, slugmap, prefix, fn):
        rows_html = "".join(
            f'<li><div class="row"><a class="t" href="{prefix}/{esc(slugmap[name])}.html">{esc(name)}</a>'
            f'<span class="val">{len(g)}</span></div></li>'
            for name, g in sorted(group.items(), key=lambda kv: (-len(kv[1]), kv[0])))
        body = (f'<h1>{esc(title)}</h1><p class="lead">{esc(lead)}</p><ul class="list">{rows_html}</ul>'
                f'<p class="meta"><a href="index.html">All open tenders</a></p>')
        write(out / "tenders" / fn, f"{title} — open tenders — Tender Alarm", lead,
              body, "../", f"{base_url}/tenders/{fn}")
        urls.append(f"/tenders/{fn}")

    index_of("Open tenders by category",
             "Current Australian Government approach-to-market notices grouped by category.",
             by_cat, cat_slugs, "category", "categories.html")
    index_of("Open tenders by agency",
             "Current Australian Government approach-to-market notices grouped by buying agency.",
             by_ag, ag_slugs, "agency", "agencies.html")
    return urls


def _money(v):
    if v is None:
        return "-"
    if v >= 1_000_000_000:
        return f"A${v/1_000_000_000:.1f}B"
    if v >= 1_000_000:
        return f"A${v/1_000_000:.2f}M"
    return f"A${v:,.0f}"
