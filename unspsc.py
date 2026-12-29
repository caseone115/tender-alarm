#!/usr/bin/env python3
"""UNSPSC category titles for Tender Alarm.

AusTender's OCDS API gives the 8-digit UNSPSC code for a contract but not its
name. Using only the first two digits (the segment) puts 47 different codes
under the one label "Management and business professionals", which makes the
category pages duplicate each other and hides what the code really means
(80120000 is legal services, 80111600 is temporary personnel).

The code -> title list is the UNSPSC English release published by the United
Nations Development Programme (UNSPSC is a UNDP trademark; the code list is
published for public use). data/unspsc_titles.tsv.gz holds all 158,463 codes
so codes that appear in future awards resolve without a rebuild.

Usage (only when the official list is updated):
  python3 unspsc.py <path to unspsc-english-*.xlsx>
"""
from __future__ import annotations
import gzip, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "data" / "unspsc_titles.tsv.gz"

_cache: dict[str, str] | None = None


def load() -> dict[str, str]:
    global _cache
    if _cache is None:
        _cache = {}
        if FILE.exists():
            with gzip.open(FILE, "rt", encoding="utf-8") as f:
                for line in f:
                    code, _, title = line.rstrip("\n").partition("\t")
                    if code and title:
                        _cache[code] = title
    return _cache


ACRONYMS = {"it", "ict", "cctv", "hvac", "mis", "hr", "pr", "av", "uhf", "vhf", "gps", "led", "lcd",
            "pdf", "pos", "ups", "sms", "voip", "lan", "wan", "pc", "pcb", "pvc", "ppe", "rsf", "xray"}
KEEP_CAPS = {"hv", "hv", "mri", "ct"}


def sentence_case(title: str) -> str:
    """'Education and Training Services' -> 'Education and training services'.

    Acronyms (all caps) and hyphenated/camel-case tokens are left alone so
    titles like 'MIS and HVAC maintenance' keep their meaning.
    """
    words = (title or "").split()
    out = []
    for i, w in enumerate(words):
        if i == 0:
            out.append(w)
            continue
        if re.search(r"[A-Z]{2,}", w) or re.search(r"[a-z][A-Z]", w) or w.lower() in ACRONYMS:
            out.append(w)
        else:
            out.append(w.lower())
    return " ".join(out)


def name_for(code: str, fallback: str = "") -> str:
    """Readable category name for a UNSPSC code.

    Codes retired from the current UNSPSC release (e.g. 81111000) fall back to
    their parent class, then family, then segment, and finally to the caller's
    plain-English segment label.
    """
    code = (code or "").strip()
    titles = load()
    for cut in (code, code[:6] + "00", code[:4] + "0000", code[:2] + "000000"):
        t = titles.get(cut)
        if t:
            return sentence_case(t)
    return fallback or ""


# ---------------------------------------------------------------- rebuild

def refresh_from_xlsx(path: str) -> int:
    """Rebuild data/unspsc_titles.tsv.gz from the official UNSPSC xlsx.

    Standard library only: the sheet is read straight out of the zip.
    """
    import xml.etree.ElementTree as ET
    import zipfile

    z = zipfile.ZipFile(path)
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    shared = ["".join(t.text or "" for t in si.iter(ns + "t"))
              for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]

    def cell(c):
        v = c.find(ns + "v")
        if v is None:
            return ""
        return shared[int(v.text)] if c.get("t") == "s" else (v.text or "")

    def colnum(ref):
        n = 0
        for ch in "".join(ch for ch in ref if ch.isalpha()):
            n = n * 26 + ord(ch) - 64
        return n

    titles: dict[str, str] = {}
    header = None
    with z.open("xl/worksheets/sheet1.xml") as f:
        for _ev, el in ET.iterparse(f, events=("end",)):
            if el.tag != ns + "row":
                continue
            vals = {colnum(c.get("r")): cell(c) for c in el}
            if header is None:
                if "Key" in vals.values():
                    header = {v: k for k, v in vals.items()}
                el.clear()
                continue
            for lvl in ("Segment", "Family", "Class", "Commodity"):
                ck, tk = header.get(lvl), header.get(lvl + " Title")
                if ck and tk:
                    code = (vals.get(ck) or "").strip()
                    title = (vals.get(tk) or "").strip()
                    if code and title:
                        titles.setdefault(code, title)
            el.clear()
    data = "\n".join(f"{k}\t{v}" for k, v in sorted(titles.items()))
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(FILE, "wt", encoding="utf-8", compresslevel=9) as f:
        f.write(data)
    return len(titles)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"{len(load())} codes in {FILE}")
    else:
        print(f"wrote {refresh_from_xlsx(sys.argv[1])} codes to {FILE}")
