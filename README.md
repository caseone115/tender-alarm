# Tender Alarm

A free, searchable record of Australian Government contract awards, generated from
the AusTender Open Contracting Data Standard API and published as a static site.

- `etl.py` — pulls contract notices from `api.tenders.gov.au` into `data/tenders.db`
- `sitegen.py` — renders `docs/` (the published site)

Data: AusTender contract notices, Department of Finance, CC-BY 3.0 AU.
Tender Alarm is independent and not affiliated with the Australian Government.
