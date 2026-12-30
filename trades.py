#!/usr/bin/env python3
"""Trade landing pages for Tender Alarm.

The category pages are named after the UNSPSC code list ("Temporary personnel
services", "Building and facility maintenance and repair services"), which is
accurate but not how a small business searches. A cleaner searches "cleaning
tenders", a landscaper "landscaping contracts". These pages map a plain trade
name to the UNSPSC categories that carry that trade's awards and publish the
public record for it: who buys, who wins, what is ending soon, the latest
notices, and links to the category pages.

Pages are built from the same contracts table as the rest of the site; a trade
is a set of keyword patterns tested against the category titles, so a new
UNSPSC code picked up by the daily ETL lands in the right trade without a code
change. Nothing is fabricated: every count and value is summed from the db.
"""
from __future__ import annotations
import html, re, sqlite3
from collections import Counter, defaultdict
from datetime import datetime, date
from pathlib import Path
import unspsc

SITE = "Tender Alarm"
BASE_URL = "https://caseone115.github.io/tender-alarm"

# slug, display name, regex on the lowercase UNSPSC category title, exclude
# regex, and a short trade-specific intro. The name is used inside sentences
# ("cleaning contracts", "government cleaning tenders"), so keep it a noun
# phrase that reads after "government".
TRADES = [
 dict(slug="cleaning", name="cleaning", label="Cleaning companies",
      match=r"\bclean|janitor|hygiene|housekeeping", exclude=r"equipment|supplies|hazardous|waste",
      intro="Office, school, hospital and site cleaning is bought by agencies all over Australia, usually as a "
            "multi-year schedule of rates with a regular service and periodic extras. The buyers are as varied as "
            "the properties they hold, so the useful question is not whether there is cleaning work, but which "
            "buildings are coming out of contract."),
 dict(slug="landscaping-gardening", name="landscaping and gardening", label="Landscapers & gardeners",
      match=r"landscap|garden|horticult|arbor|\bmow|turf|nursery", exclude=r"machinery|equipment|materials",
      intro="Grounds maintenance, horticulture and landscaping are bought across the country, by big property "
            "holders and small local offices alike. Contracts are often modest in value and renewed quietly, which "
            "is exactly why the award record is worth reading: the renewal date is the opportunity."),
 dict(slug="it-services", name="IT services", label="IT companies",
      match=r"computer|software|information technology|data processing|programming|\bict\b|"
            r"^data services$|system and system component administration",
      exclude=r"telecommunications services|telephone|mobile communications",
      intro="Information technology is the Commonwealth's biggest category of spend: hardware, software, SaaS, "
            "support, programmers and consulting. It is also the most crowded. Read the buyers and incumbents "
            "below to find the niche where you are not competing with a multinational on price."),
 dict(slug="security-services", name="security", label="Security companies",
      match=r"security|guard|surveillance|crowd control|access control", exclude=r"aircraft",
      intro="Security guarding, surveillance, access control and crowd management are bought by agencies with "
            "public-facing sites: galleries, airports, courts, hospitals and offices. Licensing requirements are "
            "strict, the contracts are long, and the incumbents are listed below."),
 dict(slug="construction", name="construction and building", label="Builders & construction",
      match=r"construction|building|civil engineering|concrete|earthwork|roofing|carpentr|scaffold|demolition",
      exclude=r"aircraft|lease and rental|cleaning|maintenance and repair|equipment|products",
      intro="Construction and building work is bought as both capital projects and smaller fit-outs and site works. "
            "Large jobs are advertised openly; a lot of smaller work goes to suppliers already known to the buyer. "
            "What is awarded, and to whom, tells you where to put your name."),
 dict(slug="catering", name="catering", label="Caterers",
      match=r"catering|food|beverage|restaurant|hospitality|banquet", exclude=r"equipment|industries",
      intro="Catering, food supply and hospitality are bought for events, conferences, training, aged care and "
            "detention. Contracts are usually small and frequent, decided locally, and the published award record "
            "shows which offices buy most."),
 dict(slug="training", name="training", label="Trainers & RTOs",
      match=r"training|education|course|tuition", exclude=r"supplies|aids|materials",
      intro="Training and education services are bought across government: compliance training, professional "
            "development, specialist skills, and programs delivered to the public. Most awards run to registered "
            "training organisations with a standing panel place."),
 dict(slug="labour-hire", name="labour hire and recruitment", label="Labour hire & recruitment",
      match=r"personnel|recruitment|labour|staffing|employment|temporary|human resources",
      exclude=r"unemployment",
      intro="Temporary personnel and recruitment is the single largest category of Commonwealth contract notices by "
            "count. Most of it runs through panels and labour-hire arrangements; the award record shows which "
            "agencies spend most and which suppliers hold the places."),
 dict(slug="building-maintenance", name="building maintenance", label="Building maintenance & trades",
      match=r"building and facility maintenance|building maintenance|facility maintenance|repair services|plumbing|"
            r"hvac|carpentry|painting|air conditioning",
      exclude=r"software|vehicle|computer|aircraft|equipment",
      intro="Plumbing, HVAC, carpentry, painting and general facility maintenance are the day-to-day works that keep "
            "Commonwealth buildings running. Contracts range from a single repair job to a multi-site facility "
            "management arrangement."),
 dict(slug="marketing-advertising", name="marketing and advertising", label="Marketing & advertising",
      match=r"advertising|marketing|public relations|branding", exclude=r"network|equipment",
      intro="Advertising campaigns, public relations and marketing strategy are bought by nearly every agency with "
            "a message to deliver. Campaigns are run through panel agencies; the award record shows who holds the "
            "place and for how long."),
 dict(slug="legal", name="legal", label="Law firms",
      match=r"legal", exclude=r"",
      intro="Legal services is one of the largest categories by count: advice, litigation, and counsel engaged by "
            "every department. Much of it is bought through standing panels of firms, refreshed periodically."),
 dict(slug="accounting-audit", name="accounting and audit", label="Accountants & auditors",
      match=r"accounting|audit|bookkeep|financial evaluation", exclude=r"taxicab",
      intro="Audit and accounting services are bought by agencies with statutory reporting obligations and by "
            "programs that need independent assurance. Appointments are made for fixed terms, so the expiry date "
            "is the next opportunity."),
 dict(slug="health-medical", name="health and medical", label="Health & medical suppliers",
      match=r"health|medical|nursing|dental|pharma|pathology", exclude=r"training|equipment",
      intro="Health programs, clinical services, pharmaceuticals and medical research are bought by the health "
            "portfolio and by agencies that owe their staff a duty of care. Values are large and the buying is "
            "formal."),
 dict(slug="transport-freight", name="transport and freight", label="Transport & freight",
      match=r"transport|freight|logistic|courier|haulage|warehous|removal|cargo",
      exclude=r"components|vehicles|aircraft|military|\bwar\b|weapon|equipment|mailing services",
      intro="Freight, courier, removals, warehousing and passenger transport are bought continuously across the "
            "country. Contracts are usually regional and renewed on end date."),
 dict(slug="waste-recycling", name="waste and recycling", label="Waste & recycling",
      match=r"waste|recycl|rubbish|refuse", exclude=r"water and sewer|water and wastewater",
      intro="Refuse collection, recycling and hazardous waste disposal are bought site by site, and the "
            "obligations (and penalties) are strict. Small numbers of contracts, large values, long terms."),
 dict(slug="translation-interpreting", name="translation and interpreting", label="Translators & interpreters",
      match=r"translation|interpret", exclude=r"",
      intro="Interpreters and written translation are bought for courts, health, services and public programs. "
            "Most panels are open to small practices and sole practitioners."),
 dict(slug="printing", name="printing and design", label="Printers & designers",
      match=r"printing|publishing|graphic design", exclude=r"",
      intro="Print, publication and graphic design work is bought by agencies for reports, campaigns and public "
            "information. Jobs are small, frequent and decided quickly."),
 dict(slug="events", name="events", label="Event managers",
      match=r"\bevents?\b|conference|exhibition|meeting facilit", exclude=r"",
      intro="Events management, conference venues and exhibition services are bought for forums, consultations "
            "and launches. The buying is spread across every portfolio."),
 dict(slug="engineering-consulting", name="engineering and consulting", label="Engineers & consultants",
      match=r"engineering|management advisory|project management|strategic planning|consultation",
      exclude=r"information technology consultation",
      intro="Engineering, project management and management consulting are bought through panels and open "
            "tenders, with values in the millions. The buyers are the big delivery agencies."),
 dict(slug="fleet-vehicles", name="fleet and vehicles", label="Fleet & automotive",
      match=r"motor vehicle|fleet|automotive|\btyre\b|\btire\b|vehicle maintenance|vehicle bodies|vehicle rental|"
            r"vehicle leasing|vehicle hire",
      exclude=r"insurance|retirement|components|\bwar\b",
      intro="Vehicles, fleet management, servicing and tyres are bought by every agency that runs a fleet, which "
            "is most of them. Fleet management services are the larger contracts."),
 dict(slug="furniture-office", name="office furniture", label="Furniture & office supplies",
      match=r"furniture|office supplies|stationery|workstation|office package", exclude=r"",
      intro="Office furniture, workstations and stationery are bought for fit-outs and daily operations. "
            "Mostly small awards, decided by individual offices."),
 dict(slug="electrical", name="electrical", label="Electrical contractors",
      match=r"electrical|electric|lighting|solar", exclude=r"equipment and components|pneumatic",
      intro="Electrical works, lighting, cabling and solar are bought by agencies with buildings to maintain and "
            "sites to power. Contract sizes range from a single lighting upgrade to multi-year service contracts."),
 dict(slug="environmental-consulting", name="environmental consulting", label="Environmental consultants",
      match=r"environmental|earth science|ecolog|contaminat|remediat|heritage|hydrogeolog",
      exclude=r"management system|equipment",
      intro="Environmental management, impact assessment, contaminated-site work, ecology and heritage studies are "
            "bought by agencies before they build, dig or change how a site is used. Much of it is bought through "
            "panels and standing offers, so the award record shows who holds a place and when it is next renewed."),
 dict(slug="fuel-supply", name="fuel supply", label="Fuel suppliers",
      match=r"\bfuel|petroleum|diesel|petrol|lubricant|gasoline|bunker", exclude=r"equipment|storage tank",
      intro="Diesel, petrol, lubricants and gas are bought wherever an agency runs vehicles, generators or vessels: "
            "fleets, depots, hospitals, emergency services and defence sites. Supply is usually a standing offer or "
            "a card arrangement, and the award record names the supplier that holds it."),
 dict(slug="property-leasing-management", name="property management and leasing",
      label="Property managers & landlords",
      match=r"lease and rental of property|property management|real estate", exclude=r"",
      intro="The Commonwealth leases office space across the country and pays property managers to run it. Lease "
            "awards name the landlord and the building; property management awards name the firm managing the "
            "tenancy. Both show a landlord or a property manager where the next requirement is."),
 dict(slug="management-consulting", name="management consulting", label="Management consultants",
      match=r"management support|business administration|project administration|procurement services|"
            r"business intelligence consulting|corporate objectives", exclude=r"",
      intro="Management support, business administration, procurement advice, project planning and policy "
            "development are bought across every portfolio. It is the broadest services market in the "
            "Commonwealth and the most relationship-driven: the buyers below are the client, and the incumbents "
            "are who you would be replacing."),
 dict(slug="agriculture", name="agriculture and farming", label="Agriculture & farming",
      match=r"crop production|livestock|farming|agricultur|veterinar|forestry|fishing|aquacultur",
      exclude=r"equipment|machinery",
      intro="Crop production, livestock services, fisheries and forestry work is bought by the agriculture "
            "portfolio, research agencies and land managers. Contracts are seasonal and regional, and the same "
            "suppliers appear year after year."),
 dict(slug="community-services", name="community services", label="Community services providers",
      match=r"community and social|independent living|vocational rehabilitation|psychologist|counsel|welfare|"
            r"disability", exclude=r"",
      intro="Community and social services, rehabilitation, independent-living aids and psychology services are "
            "bought by the social services, health and justice portfolios. Award values are often modest and the "
            "buyers are program areas rather than central procurement, so the agency list below is the map."),
 dict(slug="laboratory-scientific", name="laboratory and scientific supply",
      label="Lab & scientific suppliers",
      match=r"laboratory|scientific|measuring and observing|testing instrument|spectrom|microscop",
      exclude=r"medical equipment",
      intro="Laboratory equipment, consumables, instruments and testing supplies are bought by research "
            "institutes, hospitals, forensic and environmental labs and universities. Awards are frequent and "
            "small, which suits a specialist supplier with a defined product range."),
 dict(slug="aviation", name="aviation", label="Aviation & aircraft",
      match=r"aircraft|aviation|airport|aerodrome|avionics",
      exclude=r"military|\bwar\b|weapons|unmanned|components|simulat|reconnaissance",
      intro="Aircraft, maintenance, parts and aviation support are bought by agencies that fly: surveillance, "
            "transport, emergency services, research and training. Airworthiness and certification requirements "
            "narrow the field, and the suppliers that hold the work are listed below."),
 dict(slug="safety-workwear", name="safety equipment and workwear", label="Safety gear & workwear",
      match=r"personal safety|protective|fire fighting|uniform|clothing|workwear|footwear",
      exclude=r"weapons|ammunition|security and personal safety",
      intro="Personal protective equipment, uniforms, clothing and fire-fighting gear are bought by every agency "
            "with a workforce in the field: emergency services, corrections, defence, construction and "
            "maintenance. Ranges are bought on standing offers, so the renewal is the opening."),
 dict(slug="mailing-records", name="mailing and records management",
      label="Mail houses & records management",
      match=r"mailing|document storage|library or documentation|transcribing|records manage", exclude=r"",
      intro="Bulk mail, transcribing, document storage and library services are bought by agencies with records to "
            "move, keep or hand over. Mail houses and records-storage firms hold these contracts for years, and "
            "the award record shows which agency holds which."),
 dict(slug="marine-vessels", name="marine and boat building", label="Marine & boatbuilders",
      match=r"\bmarine\b|\bboats?\b|vessel|maritime|shipbuild|subsea|barge|ferry|harbour|naval",
      exclude=r"military|weapon|aircraft|defence|defense",
      intro="Vessels, marine craft, ferries, barges and marine systems are bought by agencies that work on the "
            "water: defence and border patrol, emergency services, research, ports and training. Build, refit "
            "and survey work is awarded to a small field of Australian yards and specialist suppliers, and the "
            "award record names them."),
 dict(slug="telecommunications", name="telecommunications", label="Telco & comms suppliers",
      match=r"telecommunication|communications device|network equipment|mobile phone|telephone service|"
            r"data voice",
      exclude=r"components for information technology",
      intro="Communications devices, network equipment, mobile phones, telephone and media services are bought "
            "by every agency that runs a network: radios, handsets, PABX and unified comms, cabling and carriage. "
            "Much of it runs through whole-of-government panels and standing offers, so the award record shows "
            "who holds the place and when it is next refreshed."),
 dict(slug="research-evaluation", name="research and evaluation", label="Researchers & evaluators",
      match=r"research programs|research and experimentation|\bstatistics?\b|market research|"
            r"economic or financial evaluation",
      exclude=r"military|defence|defense",
      intro="Program evaluations, statistical collections, surveys, market research and research programs are "
            "bought by policy agencies, health and education portfolios and regulators. Awards go to "
            "universities, research institutes, survey firms and specialist consultancies, usually for a fixed "
            "term tied to a program cycle."),
]


def _esc(s):
    return html.escape(s or "", quote=True)


def _money(v):
    if v is None:
        return "-"
    if v >= 1_000_000_000:
        return f"A${v/1_000_000_000:.1f}B"
    if v >= 1_000_000:
        return f"A${v/1_000_000:.2f}M"
    return f"A${v:,.0f}"


def _d(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).strftime("%d %b %Y")
    except Exception:
        return ""


def _n(k: int, word: str = "contract notices") -> str:
    return f"{k:,} {word[:-1] if k == 1 else word}"


def _item(c, root):
    return (f'<li><div class="row"><a class="t" href="{root}contracts/{_esc(c["slug"])}.html">{_esc(c["title"])}</a>'
            f'<span class="val">{_money(c["value"])}</span></div>'
            f'<div class="meta">{_esc(c["agency"])} &rarr; {_esc(c["supplier"] or "supplier not published")}'
            f' &middot; {_d(c["published"])}</div></li>')


def trades_for_category(cat_title: str) -> list:
    """The TRADES entries whose regex matches this UNSPSC category title."""
    return [tr for tr in TRADES if _match(tr, cat_title)]


def category_panel(cat_title: str, root: str = "../") -> str:
    """One-line panel on a category page pointing at the trade page it belongs to.

    A category page is named after its UNSPSC code (\"Temporary personnel
    services\"); the trade page is what a business actually searches for. The
    link only appears when a trade regex matches the category title, so it can
    never point at a page that was not built.
    """
    hits = trades_for_category(cat_title)
    if not hits:
        return ""
    links = " or ".join(
        f'<a href="{root}trades/{tr["slug"]}.html">government {_esc(tr["name"])} contracts</a>'
        for tr in hits[:2])
    return (f'<p class="panel">Read this by trade: {links} &mdash; who buys, who wins and '
            f'what is ending soon.</p>')


def links_panel(root: str = "") -> str:
    """Small panel pointing at the trade index; used on the categories page."""
    return (f'<p class="panel"><strong>Looking for work in your trade?</strong> '
            f'<a href="{root}trades.html">Government contracts by trade</a> &mdash; cleaning, IT, security, '
            f'building maintenance, catering and more.</p>')


def _match(trade, cat_title: str) -> bool:
    t = (cat_title or "").lower()
    if trade.get("exclude") and re.search(trade["exclude"], t):
        return False
    return bool(re.search(trade["match"], t))


def build(con, out: Path, write, band: str, base_url: str = BASE_URL) -> list[str]:
    """Write /trades/<slug>.html and /trades.html; return the sitemap URLs."""
    con.row_factory = sqlite3.Row
    rows = []
    for r in con.execute("SELECT * FROM contracts ORDER BY published DESC, value DESC"):
        c = dict(r)
        c["slug"] = (c["cn_id"] or c["ocid"]).replace("/", "-")
        c["category"] = unspsc.name_for(c.get("category_code"), c.get("category")) or ""
        rows.append(c)

    # Contract slugs that really have a page (every award does; used for expiring rows).
    local_slugs = {c["slug"] for c in rows}

    try:
        exp_rows = [dict(r) for r in con.execute(
            "SELECT * FROM expiring WHERE end_date >= date('now') ORDER BY value DESC")]
    except sqlite3.OperationalError:
        exp_rows = []
    for r in exp_rows:
        r["slug"] = (r["cn_id"] or r["ocid"]).replace("/", "-")

    # Category totals for the "categories in this trade" list.
    cat_stats = defaultdict(lambda: [0, 0.0, ""])
    for c in rows:
        code = c["category_code"] or ""
        if not code:
            continue
        e = cat_stats[code]
        e[0] += 1
        e[1] += c["value"] or 0
        e[2] = c["category"]

    out.mkdir(parents=True, exist_ok=True)
    (out / "trades").mkdir(exist_ok=True)
    urls: list[str] = []
    index_items = []

    for tr in TRADES:
        hit = [c for c in rows if _match(tr, c["category"])]
        if not hit:
            continue
        name = tr["name"]
        tot = sum(c["value"] or 0 for c in hit)
        codes = Counter(c["category_code"] for c in hit)
        matched_codes = [code for code, _ in codes.most_common()]

        ag = defaultdict(lambda: [0, 0.0])
        for c in hit:
            k = c["agency_slug"] or c["agency"]
            ag[(k, c["agency"])][0] += 1
            ag[(k, c["agency"])][1] += c["value"] or 0
        top_ag = sorted(ag.items(), key=lambda kv: -kv[1][1])[:10]

        su = defaultdict(lambda: [0, 0.0, ""])
        for c in hit:
            if c["supplier"]:
                e = su[c["supplier_slug"] or c["supplier"]]
                e[0] += 1
                e[1] += c["value"] or 0
                e[2] = c["supplier"]
        top_su = sorted(su.items(), key=lambda kv: -kv[1][1])[:10]

        exp_hit = [r for r in exp_rows if r.get("category_code") in matched_codes]

        # ---- body
        body = (f'<h1>Government {_esc(name)} contracts and tenders</h1>'
                f'<p class="lead">{len(hit):,} Australian Government {_esc(name)} contract notices worth '
                f'{_money(tot)} were published on AusTender in the 12 months to {_d(max((c["published"] or "") for c in hit))}, '
                f'across {len(ag):,} agencies. Who buys, who wins, and what is ending soon.</p>'
                + band
                + f'<p>{_esc(tr["intro"])}</p>')

        body += ('<div class="panel"><h2>Who buys ' + _esc(name) + ' work</h2><ul class="list">'
                 + "".join(
                     (f'<li><div class="row"><a class="t" href="../agency/{_esc(sl)}.html">{_esc(nm)}</a>'
                      f'<span class="val">{_money(v[1])}</span></div>'
                      f'<div class="meta">{_n(v[0])}</div></li>')
                     if (out / "agency" / f"{sl}.html").exists()
                     else (f'<li><div class="row"><span>{_esc(nm)}</span><span class="val">{_money(v[1])}</span></div>'
                           f'<div class="meta">{_n(v[0])}</div></li>')
                     for (sl, nm), v in top_ag)
                 + '</ul></div>')

        body += ('<div class="panel"><h2>Who wins ' + _esc(name) + ' work</h2><ul class="list">'
                 + "".join(
                     (f'<li><div class="row"><a class="t" href="../supplier/{_esc(sl)}.html">{_esc(v[2])}</a>'
                      f'<span class="val">{_money(v[1])}</span></div>'
                      f'<div class="meta">{_n(v[0])}</div></li>')
                     if (out / "supplier" / f"{sl}.html").exists()
                     else (f'<li><div class="row"><span>{_esc(v[2])}</span><span class="val">{_money(v[1])}</span></div>'
                           f'<div class="meta">{_n(v[0])}</div></li>')
                     for sl, v in top_su)
                 + '</ul><p class="meta">Awarded suppliers, summed from the notices on this site. '
                   'Names are as published.</p></div>')

        if exp_hit:
            exp_tot = sum(r["value"] or 0 for r in exp_hit)
            body += (f'<div class="panel"><h2>Ending soon: {len(exp_hit):,} {_esc(name)} contracts</h2>'
                     f'<p>{len(exp_hit):,} {_esc(name)} contracts worth {_money(exp_tot)} reach their end date in the '
                     f'next 12 months. An end date is when the buyer has to decide what happens next &mdash; extend, '
                     f're-award or stop. <a href="../expiring.html">Browse all contracts expiring soon</a>.</p>'
                     '<ul class="list">'
                     + "".join(
                         (f'<li><div class="row"><a class="t" href="../contracts/{_esc(r["slug"])}.html">'
                          f'{_esc(r["title"])}</a><span class="val">{_money(r["value"])}</span></div>'
                          f'<div class="meta">{_esc(r["agency"])} &rarr; {_esc(r["supplier"] or "supplier not published")}'
                          f' &middot; ends {_d(r["end_date"])}</div></li>')
                         if r["slug"] in local_slugs else
                         (f'<li><div class="row"><span>{_esc(r["title"])}</span>'
                          f'<span class="val">{_money(r["value"])}</span></div>'
                          f'<div class="meta">{_esc(r["agency"])} &rarr; {_esc(r["supplier"] or "supplier not published")}'
                          f' &middot; ends {_d(r["end_date"])}</div></li>')
                         for r in exp_hit[:8])
                     + '</ul></div>')

        body += ('<div class="panel"><h2>Categories that make up ' + _esc(name) + ' buying</h2><ul class="list">'
                 + "".join(
                     f'<li><div class="row"><a class="t" href="../category/{_esc(code)}.html">'
                     f'{_esc(cat_stats[code][2])}</a><span class="val">{_money(cat_stats[code][1])}</span></div>'
                     f'<div class="meta">{_n(cat_stats[code][0])} &middot; UNSPSC {_esc(code)}</div></li>'
                     for code in matched_codes)
                 + '</ul></div>')

        body += ('<h2>Latest ' + _esc(name) + ' contracts awarded</h2><ul class="list">'
                 + "".join(_item(c, "../") for c in hit[:15]) + '</ul>')

        body += ('<p class="meta">Open tenders accepting responses right now are published on AusTender at '
                 '<a href="https://www.tenders.gov.au/atm" rel="nofollow">tenders.gov.au/atm</a> &mdash; Tender Alarm '
                 'lists what has been awarded and what is expiring. '
                 '<a href="../trades.html">All trades</a> &middot; <a href="../categories.html">all categories</a> '
                 '&middot; <a href="../expiring.html">contracts expiring soon</a> &middot; '
                 '<a href="../guides/contracts-expiring-soon.html">how to work backwards from an end date</a>.</p>')

        path = f"trades/{tr['slug']}.html"
        title = f"Government {name} contracts and tenders in Australia — {SITE}"
        desc = (f"{len(hit)} Australian Government {name} contract notices worth {_money(tot)} in 12 months: "
                f"the agencies that buy, the suppliers that win, and {len(exp_hit)} contracts ending soon.")
        write(out / path, title, desc, body, "../", f"{base_url}/{path}")
        urls.append(f"/{path}")
        index_items.append((tr["slug"], tr["label"], len(hit), tot, len(ag)))

    # ---- trade index
    body = ('<h1>Government contracts by trade</h1>'
            '<p class="lead">The same public award record, grouped the way a business searches: by trade rather '
            'than by UNSPSC code. Each page shows who buys, who wins, what is ending soon and the latest notices.</p>'
            + band
            + '<ul class="list">'
            + "".join(f'<li><div class="row"><a class="t" href="trades/{_esc(sl)}.html">{_esc(lbl)}</a>'
                      f'<span class="val">{_money(tot)}</span></div>'
                      f'<div class="meta">{n:,} contract notices &middot; {na:,} agencies</div></li>'
                      for sl, lbl, n, tot, na in sorted(index_items, key=lambda t: -t[3]))
            + '</ul>'
            + '<p class="meta">Figures are the AusTender contract notices published in the last 12 months, as '
              'published by the procuring entities. <a href="categories.html">All UNSPSC categories</a> &middot; '
              '<a href="expiring.html">contracts expiring soon</a>.</p>')
    write(out / "trades.html", f"Government contracts by trade (cleaning, IT, security, construction) — {SITE}",
          "Australian Government contract awards grouped by trade: cleaning, IT services, security, construction, "
          "catering, maintenance and more — who buys, who wins and what is ending soon.",
          body, "", f"{base_url}/trades.html")
    return ["/trades.html"] + urls
