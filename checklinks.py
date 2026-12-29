#!/usr/bin/env python3
"""Check every internal link in docs/ resolves to a file that exists.

Relative hrefs are resolved against the page's own directory, exactly as a
browser would, so a wrong ../ depth is caught. External links are skipped.
Usage: checklinks.py   (exit 1 if any broken link)
"""
from __future__ import annotations
import re, sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urldefrag

OUT = Path(__file__).resolve().parent / "docs"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "link", "script", "img"):
            return
        for k, v in attrs:
            if k in ("href", "src") and v:
                self.hrefs.append(v)


def main():
    pages = sorted(OUT.rglob("*.html"))
    broken = []
    checked = 0
    cache = {}
    for page in pages:
        p = Links()
        try:
            p.feed(page.read_text(encoding="utf-8"))
        except Exception as e:
            broken.append((str(page.relative_to(OUT)), f"unreadable: {e}"))
            continue
        for href in p.hrefs:
            if href.startswith(("http://", "https://", "//", "mailto:", "#", "data:")):
                continue
            target, _ = urldefrag(href)
            target = unquote(target).split("?")[0]
            if not target:
                continue
            checked += 1
            if target.startswith("/"):
                # site-absolute: treat as relative to docs root (Pages base path aware)
                cand = [OUT / target.lstrip("/")]
            else:
                cand = [page.parent / target]
            ok = False
            for c in cand:
                rp = c.resolve()
                if rp.is_file() or (rp.is_dir() and (rp / "index.html").is_file()):
                    ok = True
                    break
            if not ok:
                broken.append((str(page.relative_to(OUT)), href))
    kinds = Counter(h for _, h in broken)
    print(f"pages {len(pages)} internal links checked {checked} broken {len(broken)}")
    for pg, h in broken[:40]:
        print("  BROKEN", pg, "->", h)
    if broken:
        print("top broken targets:", kinds.most_common(10))
        sys.exit(1)


if __name__ == "__main__":
    main()
