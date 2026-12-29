#!/usr/bin/env python3
"""Submit every page of the site to IndexNow (Bing, Yandex, Seznam, DuckDuckGo).

The key file must sit at https://<site>/<key>.txt - this script writes it into
docs/ and posts the URLs. Bing is the main consumer; Google ignores IndexNow.
Each request carries at most 10,000 URLs, so the list is sent in batches.

Usage:
  indexnow.py               # submit every page
  indexnow.py --prefix /expiring   # only pages under one path
"""
import json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEY = "8f3c1d7a4b2e4f90a6c5d3e1b7f29a41"
BASE = "https://caseone115.github.io/tender-alarm"
BATCH = 10000


def urls(prefix: str = ""):
    out = []
    for p in (ROOT / "docs").rglob("*.html"):
        rel = "/" + str(p.relative_to(ROOT / "docs")).replace("index.html", "")
        if prefix and not rel.startswith(prefix):
            continue
        out.append(BASE + rel)
    return out


def main():
    (ROOT / "docs" / f"{KEY}.txt").write_text(KEY)
    prefix = ""
    if "--prefix" in sys.argv:
        prefix = sys.argv[sys.argv.index("--prefix") + 1]
    u = urls(prefix)
    if "--limit" in sys.argv:
        u = u[: int(sys.argv[sys.argv.index("--limit") + 1])]
    sent = 0
    for i in range(0, len(u), BATCH):
        chunk = u[i:i + BATCH]
        body = json.dumps({"host": "caseone115.github.io", "key": KEY,
                           "keyLocation": f"https://caseone115.github.io/{KEY}.txt",
                           "urlList": chunk}).encode()
        req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                     headers={"Content-Type": "application/json; charset=utf-8",
                                              "User-Agent": "TenderAlarm/1.0 (+https://caseone115.github.io/tender-alarm/)"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                print("IndexNow:", r.status, len(chunk), "urls", flush=True)
                sent += len(chunk)
        except Exception as e:
            print("IndexNow failed:", e, "batch", i, flush=True)
    print("IndexNow total sent:", sent)


if __name__ == "__main__":
    main()
