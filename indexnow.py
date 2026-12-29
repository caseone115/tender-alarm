#!/usr/bin/env python3
"""Submit every page of the site to IndexNow (Bing, Yandex, Seznam, DuckDuckGo).

The key file must sit at https://<site>/<key>.txt - this script writes it into
docs/ and posts the URLs. Bing is the main consumer; Google ignores IndexNow.
"""
import json, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEY = "8f3c1d7a4b2e4f90a6c5d3e1b7f29a41"
BASE = "https://caseone115.github.io/tender-alarm"


def urls():
    out = []
    for p in (ROOT / "docs").rglob("*.html"):
        rel = "/" + str(p.relative_to(ROOT / "docs")).replace("index.html", "")
        out.append(BASE + rel)
    return out


def main():
    (ROOT / "docs" / f"{KEY}.txt").write_text(KEY)
    u = urls()
    if "--limit" in sys.argv:
        u = u[: int(sys.argv[sys.argv.index("--limit") + 1])]
    body = json.dumps({"host": "caseone115.github.io", "key": KEY,
                       "keyLocation": f"https://caseone115.github.io/{KEY}.txt", "urlList": u[:10000]}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "TenderAlarm/1.0 (+https://caseone115.github.io/tender-alarm/)"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            print("IndexNow:", r.status, len(u), "urls")
    except Exception as e:
        print("IndexNow failed:", e)


if __name__ == "__main__":
    main()
