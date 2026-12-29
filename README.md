# Tender Alarm

**Live site: https://caseone115.github.io/tender-alarm/**

A free, searchable record of Australian Government contract awards, generated from
the AusTender Open Contracting Data Standard API and published as a static site.

- Every contract notice published on AusTender, one page each: agency, supplier,
  value, category, dates, plus the notice's neighbours and its value rank inside
  the agency.
- Contracts **expiring in the next 12 months** (`/expiring.html`) — the re-tenders
  coming, by month, category and agency.
- Hubs for every agency, supplier and category, and guides on working government
  tenders. Category names are the UNSPSC titles for the eight-digit code on each
  notice, so 80120000 reads "Legal services", not "Management and business
  professionals".

## Files

- `etl.py` — pulls contract notices from `api.tenders.gov.au` into `data/tenders.db`
- `etl_expiring.py` — pulls contracts whose period ENDS in the next N days
  (`findByDates/contractEnd`, follows `links.next` cursor pagination) into the
  `expiring` table of the same database
- `sitegen.py` — renders `docs/` (the published site) from the database
- `unspsc.py` — UNSPSC code → title lookup (`data/unspsc_titles.tsv.gz`, all
  158,463 codes); `python3 unspsc.py <official xlsx>` rebuilds the list
- `indexnow.py` — submits URLs to IndexNow (`--prefix /expiring` for one section)
- `checklinks.py` — verifies every internal link in `docs/`

Run order: `etl.py --days 7`, `etl_expiring.py --days 365`, `sitegen.py`,
`checklinks.py`, commit + push `docs/`, `indexnow.py`.

## Sitemaps

`/sitemap.xml` is a sitemap index over four files: `sitemap-hubs.xml` (index,
guides, agency/category/expiring hubs), `sitemap-suppliers.xml`, and
`sitemap-contracts-1.xml` / `-2.xml`.

Data: AusTender contract notices, Department of Finance, CC-BY 3.0 AU.
Tender Alarm is independent and not affiliated with the Australian Government.
