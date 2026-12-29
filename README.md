# Tender Alarm

A free, searchable record of Australian Government contract awards, generated from
the AusTender Open Contracting Data Standard API and published as a static site.

- `etl.py` — pulls contract notices from `api.tenders.gov.au` into `data/tenders.db`
- `etl_expiring.py` — pulls contracts whose period ENDS in the next N days
  (`findByDates/contractEnd`, follows `links.next` cursor pagination) into the
  `expiring` table of the same database
- `sitegen.py` — renders `docs/` (the published site), including the
  `/expiring.html` section (months, categories, agencies)
- `indexnow.py` — submits URLs to IndexNow (`--prefix /expiring` for one section)

Run order: `etl.py --days 7`, `etl_expiring.py --days 365`, `sitegen.py`,
commit + push `docs/`, `indexnow.py`.

Data: AusTender contract notices, Department of Finance, CC-BY 3.0 AU.
Tender Alarm is independent and not affiliated with the Australian Government.
