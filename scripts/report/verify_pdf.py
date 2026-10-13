"""Check the exported PDF: page labels, TOC page numbers, margins, overflow, orphan headings, chapter lengths."""
import re
import sys
from collections import defaultdict

from pathlib import Path

import pymupdf
sys.stdout.reconfigure(encoding="utf-8")

PDF = str(Path(__file__).resolve().parents[2] / "docs" / "report" / "StentGuard_Project_Report.pdf")
PT_IN = 72.0
L, R, T, B = 1.5 * PT_IN, 1.0 * PT_IN, 1.0 * PT_IN, 1.0 * PT_IN
TOL = 6.0

doc = pymupdf.open(PDF)
n = doc.page_count
print("physical pages:", n)

def is_contents(i):
    return len(re.findall(r"\.{5,}", doc[i].get_text())) > 3




def roman(v):
    vals = [(10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    out = ""
    for val, s in vals:
        while v >= val:
            out += s
            v -= val
    return out


def page_label(i):
    """Printed page label for physical index i (0-based), by section."""
    if i == 0:
        return None
    # the first numbered page is the certificate; front matter runs i.. until the chapters start
    chap_idx = CHAP1
    if i < chap_idx:
        return roman(i)  # certificate is physical index 1 -> i
    return str(i - chap_idx + 1)


def find_first_page(needle):
    for i in range(n):
        txt = doc[i].get_text()
        if re.search(r"^\s*" + re.escape(needle), txt, re.M):
            return i
    return None


CHAP1 = next(i for i in range(n) if not is_contents(i) and re.search(r"^Chapter 1 — ", doc[i].get_text(), re.M))
chapters_start = CHAP1
print("chapter 1 begins at physical page", chapters_start + 1, "label", page_label(chapters_start))

# footer labels: look for a short line of digits or roman numerals near the bottom centre
def footer_text(i):
    p = doc[i]
    h = p.rect.height
    words = [w for w in p.get_text("words") if w[1] > h - 70]
    return " ".join(w[4] for w in words)


bad_labels = []
for i in range(1, n):
    ft = footer_text(i).strip()
    want = page_label(i)
    if ft != want:
        bad_labels.append((i + 1, ft, want))
print("page-label mismatches:", len(bad_labels))
for row in bad_labels[:12]:
    print("   physical", row[0], "footer", repr(row[1]), "expected", repr(row[2]))

# chapter / section headings and their physical pages
heading_re = re.compile(r"^\s*(Chapter \d+ — .+?|Appendix [A-D] — .+?|References)\s*$", re.M)
headings = []
for i in range(n):
    if is_contents(i):
        continue
    for m in heading_re.finditer(doc[i].get_text()):
        headings.append((i, m.group(1).strip()))
seen = set()
unique = []
for i, h in headings:
    if h not in seen:
        seen.add(h)
        unique.append((i, h))
print("chapter and appendix headings found:", len(unique))

# TOC entries: lines of the form "<title> ....... <page>" on the contents pages
toc_entries = {}
toc_pages = [i for i in range(n) if "Table of Contents" in doc[i].get_text()[:200]]
for i in toc_pages[:1]:
    for j in range(i, min(i + 6, n)):
        text = doc[j].get_text()
        for line in text.split("\n"):
            m = re.match(r"^(.*?)\s*\.{2,}\s*(\S+)\s*$", line.strip())
            if m:
                toc_entries.setdefault(m.group(1).strip(), m.group(2))
print("TOC entries parsed:", len(toc_entries))

mismatch = []
for title, page in toc_entries.items():
    key = title
    hit = [(i, h) for i, h in unique if h == key or h.startswith(key[:30])]
    if not hit:
        continue
    i, _ = hit[0]
    want = page_label(i)
    if page != want:
        mismatch.append((title[:60], page, want))
print("TOC page-number mismatches:", len(mismatch))
for row in mismatch[:20]:
    print("   ", row)

# margins and overflow
over = []
for i in range(n):
    p = doc[i]
    for b in p.get_text("blocks"):
        x0, y0, x1, y1 = b[:4]
        if i == 0:
            continue
        if x1 > p.rect.width - R + TOL or x0 < L - TOL or y1 > p.rect.height - B + TOL + 40:
            if not (y1 > p.rect.height - 70):  # ignore footers
                over.append((i + 1, round(x0), round(x1), round(y1), b[4][:50].replace("\n", " ")))
    for img in p.get_image_info():
        x0, y0, x1, y1 = img["bbox"]
        if x1 > p.rect.width - R + TOL or x0 < L - TOL:
            over.append((i + 1, "IMAGE", round(x0), round(x1), ""))
print("margin or overflow issues:", len(over))
for row in over[:20]:
    print("   ", row)

# headings stranded at the bottom of a page (last text line is a heading)
stranded = []
for i in range(1, n):
    p = doc[i]
    lines = []
    for b in p.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            spans = ln.get("spans", [])
            if not spans:
                continue
            y = ln["bbox"][3]
            if y > p.rect.height - 80:
                continue
            lines.append((y, spans))
    if not lines:
        continue
    lines.sort(key=lambda t: t[0])
    last = lines[-1][1]
    size = max(s["size"] for s in last)
    bold = any("Bold" in s["font"] or (s["flags"] & 16) for s in last)
    text = "".join(s["text"] for s in last).strip()
    if bold and size >= 11.5 and len(text) < 120 and text:
        stranded.append((i + 1, round(size, 1), text[:60]))
print("possible stranded headings at page foot:", len(stranded))
for row in stranded[:20]:
    print("   ", row)

# chapter lengths in physical pages
ch_pages = []
for i, h in unique:
    if h.startswith("Chapter"):
        ch_pages.append((h.split(" — ")[0], i))
ch_pages.sort(key=lambda t: t[1])
end_idx = {}
for k, (name, start) in enumerate(ch_pages):
    end = ch_pages[k + 1][1] if k + 1 < len(ch_pages) else None
    end_idx[name] = (start, end)
print("pages per chapter (physical):")
app_start = next((i for i, h in unique if h.startswith("References")), n)
for name, (start, end) in end_idx.items():
    stop = end if end is not None else app_start
    print("   %s: %d" % (name, stop - start))
print("   references and appendices: %d" % (n - app_start))
print("total pages:", n)

if "--sheets" in sys.argv:
    print("contact sheets are written by make_sheets.py")
