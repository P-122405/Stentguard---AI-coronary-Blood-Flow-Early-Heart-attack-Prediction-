"""Assemble the StentGuard report into a .docx (stage 1: Pandoc + python-docx).

Stage 2 (Word COM: fields, TOC styles, PDF export) is done by finish_word.ps1.
"""
import copy
import io
import re
import subprocess
import sys
from pathlib import Path

import pypandoc
import yaml
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Emu, Inches, Pt, RGBColor
from docx.enum.style import WD_STYLE_TYPE
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
REPORT = REPO / "docs" / "report"
WORK = REPO / "build" / "report"  # gitignored build folder
WORK.mkdir(parents=True, exist_ok=True)

PAGE_W, PAGE_H = 8.27, 11.69
MARGIN_L, MARGIN_R, MARGIN_T, MARGIN_B = 1.5, 1.0, 1.0, 1.0
TEXT_W_IN = PAGE_W - MARGIN_L - MARGIN_R          # 5.77 in
TEXT_H_IN = PAGE_H - MARGIN_T - MARGIN_B          # 9.69 in
FONT = "Times New Roman"

PH_KEYS = ["ACADEMIC YEAR", "GUIDE DESIGNATION", "UNIVERSITY", "DEPARTMENT", "COLLEGE",
           "PRINCIPAL", "GUIDE", "HOD", "NAME", "USN"]
PH_RE = re.compile(r"\[(" + "|".join(re.escape(k) for k in PH_KEYS) + r")\]")
CAP_RE = re.compile(r"^\*((Fig\.|Table|Listing)\s[^*]*)\*$", re.M)
EQ_RE = re.compile(r"\$\$\n(.*?)\n\$\$", re.S)
IMG_RE = re.compile(r"!\[[^\]]*\]\(\.\./figures/([^)]+)\)")
CAP_STYLE = {"Fig.": "Figure Caption", "Table": "Table Caption", "Listing": "Listing Caption"}


def read(rel):
    return (REPORT / rel).read_text(encoding="utf-8")


def fill_placeholders(text, details):
    def rep(m):
        key = m.group(1)
        val = str(details.get(key) or "").strip()
        return val if val else '[' + key + ']{custom-style="Placeholder"}'
    return PH_RE.sub(rep, text)


def front_heading(text, style="Front Heading"):
    lines = text.split("\n")
    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
        lines[0] = '::: {custom-style="%s"}\n%s\n:::' % (style, title)
    return "\n".join(lines)


def wrap_captions(text):
    def rep(m):
        style = CAP_STYLE[m.group(2)]
        return '::: {custom-style="%s"}\n%s\n:::' % (style, m.group(1))
    return CAP_RE.sub(rep, text)


def process_equations(text, numbers):
    def rep(m):
        latex = m.group(1).strip()
        mm = re.search(r"\\qquad\s*\((\d+(?:\.\d+)*)\)\s*$", latex)
        num = None
        if mm:
            num = mm.group(1)
            latex = latex[:mm.start()].rstrip()
        numbers.append(num)
        return "$$\n" + latex + "\n$$"
    return EQ_RE.sub(rep, text)


def rewrite_image_paths(text):
    return IMG_RE.sub(lambda m: "![](%s)" % (REPORT / "figures" / m.group(1)).as_posix(), text)


def break_long_tokens(text):
    """Allow a line break after slashes in DOIs and URLs so they stay inside the margin."""
    return re.sub(r"(https?://\S+|doi:\s?\S+)", lambda m: m.group(1).replace("/", "/​"), text)


def build_references():
    raw = read("references.md").split("\n")
    entries, cur = [], None
    for line in raw:
        if line.strip() == "---":
            break
        if line.startswith("## "):
            continue
        m = re.match(r"^\[(\d+)\] (.*)$", line)
        if m:
            if cur:
                entries.append(cur)
            cur = line.strip()
        elif cur is not None and line.strip():
            cur += " " + line.strip()
    if cur:
        entries.append(cur)
    out = ["# References"]
    for e in entries:
        out.append('::: {custom-style="Reference"}\n%s\n:::' % break_long_tokens(e))
    return "\n\n".join(out), len(entries)


def build_markdown(details):
    equation_numbers = []
    parts = []

    title = front_heading(read("front_matter/00_title_page.md"), style="Title Main")
    parts.append(title)
    parts.append("@@SECTION_BREAK@@")

    for f in ["front_matter/01_certificate.md", "front_matter/02_declaration.md",
              "front_matter/03_acknowledgement.md", "front_matter/04_abstract.md"]:
        parts.append(front_heading(read(f)))

    parts.append('::: {custom-style="Front Heading"}\nTable of Contents\n:::')
    parts.append("@@TOC_CHAPTERS@@")
    parts.append('::: {custom-style="Front Heading"}\nList of Figures\n:::')
    parts.append("@@TOC_FIGURES@@")
    parts.append('::: {custom-style="Front Heading"}\nList of Tables\n:::')
    parts.append("@@TOC_TABLES@@")
    parts.append(front_heading(read("front_matter/05_abbreviations.md")))
    parts.append("@@SECTION_BREAK@@")

    chapters = ["chapters/ch01_introduction.md", "chapters/ch02_literature_survey.md",
                "chapters/ch03_system_requirements.md", "chapters/ch04_system_design.md",
                "chapters/ch05_methodology.md", "chapters/ch06_implementation.md",
                "chapters/ch07_testing.md", "chapters/ch08_results.md",
                "chapters/ch09_limitations_future.md", "chapters/ch10_conclusion.md"]
    refs_md, ref_count = build_references()
    appendices = ["chapters/appendix_a_api.md", "chapters/appendix_b_setup.md",
                  "chapters/appendix_c_demo.md", "chapters/appendix_d_source_map.md"]

    for f in chapters:
        parts.append(read(f))
    parts.append(refs_md)
    for f in appendices:
        parts.append(read(f))

    md = "\n\n".join(parts)
    md = fill_placeholders(md, details)
    md = wrap_captions(md)
    md = process_equations(md, equation_numbers)
    md = rewrite_image_paths(md)
    md = re.sub(r"(\d) %(?=[\s.,;:)\]])", lambda m: m.group(1) + " %", md)
    return md, equation_numbers, ref_count


def pandoc_convert(md, out_docx):
    src = WORK / "report.md"
    src.write_text(md, encoding="utf-8", newline="\n")
    args = ["--from=markdown+tex_math_dollars+fenced_divs+bracketed_spans+pipe_tables"
            "+fenced_code_attributes+raw_html",
            "--to=docx", "--syntax-highlighting=none", "--standalone",
            "--resource-path=" + str(REPORT),
            "--output=" + str(out_docx)]
    cmd = [pypandoc.get_pandoc_path(), str(src)] + args
    subprocess.run(cmd, check=True)


# ---------------------------------------------------------------- post-processing

def set_font(font, size=None, bold=None, italic=None, color=None):
    font.name = FONT
    rpr = font.element.get_or_add_rPr() if hasattr(font, "element") else None
    if size is not None:
        font.size = Pt(size)
    if bold is not None:
        font.bold = bold
    if italic is not None:
        font.italic = italic
    if color is not None:
        font.color.rgb = RGBColor(*color)


def style_for(doc, name, kind=WD_STYLE_TYPE.PARAGRAPH):
    try:
        return doc.styles[name]
    except KeyError:
        return doc.styles.add_style(name, kind)


def tnr_style(st):
    """Set Times New Roman on a style and remove theme-font overrides (they win over the font name)."""
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for att in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(att)) is not None:
            del rf.attrib[qn(att)]
    for att in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(att), FONT)


def tnr_defaults(doc):
    """Times New Roman as the document default, so no run falls back to a theme font."""
    dd = doc.styles.element.find(qn("w:docDefaults"))
    if dd is None:
        return
    rpr = dd.find(qn("w:rPrDefault")).find(qn("w:rPr"))
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for att in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(att)) is not None:
            del rf.attrib[qn(att)]
    for att in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(att), FONT)


def configure_styles(doc):
    for name in ["Normal", "Body Text", "First Paragraph", "Compact"]:
        st = style_for(doc, name)
        set_font(st.font, size=12)
        pf = st.paragraph_format
        pf.line_spacing = 1.5
        pf.space_before = Pt(0)
        pf.space_after = Pt(6)
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    h1 = style_for(doc, "Heading 1")
    set_font(h1.font, size=16, bold=True, color=(0, 0, 0))
    h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    h1.paragraph_format.page_break_before = True
    h1.paragraph_format.keep_with_next = True
    h1.paragraph_format.space_before = Pt(0)
    h1.paragraph_format.space_after = Pt(24)
    h1.paragraph_format.line_spacing = 1.0

    h2 = style_for(doc, "Heading 2")
    set_font(h2.font, size=14, bold=True, color=(0, 0, 0))
    h2.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h2.paragraph_format.keep_with_next = True
    h2.paragraph_format.space_before = Pt(18)
    h2.paragraph_format.space_after = Pt(9)
    h2.paragraph_format.line_spacing = 1.0

    h3 = style_for(doc, "Heading 3")
    set_font(h3.font, size=12, bold=True, color=(0, 0, 0))
    h3.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h3.paragraph_format.keep_with_next = True
    h3.paragraph_format.space_before = Pt(12)
    h3.paragraph_format.space_after = Pt(6)
    h3.paragraph_format.line_spacing = 1.0

    fh = style_for(doc, "Front Heading")
    set_font(fh.font, size=16, bold=True, color=(0, 0, 0))
    fh.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fh.paragraph_format.page_break_before = True
    fh.paragraph_format.keep_with_next = True
    fh.paragraph_format.space_after = Pt(24)
    fh.paragraph_format.line_spacing = 1.0

    tm = style_for(doc, "Title Main")
    set_font(tm.font, size=20, bold=True, color=(0, 0, 0))
    tm.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tm.paragraph_format.space_after = Pt(18)
    tm.paragraph_format.line_spacing = 1.15

    for cap in ["Figure Caption", "Table Caption", "Listing Caption"]:
        st = style_for(doc, cap)
        set_font(st.font, size=11, bold=False, italic=False, color=(0, 0, 0))
        st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        st.paragraph_format.line_spacing = 1.0
        st.paragraph_format.space_before = Pt(6)
        st.paragraph_format.space_after = Pt(10)
        st.paragraph_format.keep_with_next = True

    ref = style_for(doc, "Reference")
    set_font(ref.font, size=12)
    ref.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    ref.paragraph_format.line_spacing = 1.15
    ref.paragraph_format.left_indent = Inches(0.45)
    ref.paragraph_format.first_line_indent = Inches(-0.45)
    ref.paragraph_format.space_after = Pt(8)

    code = style_for(doc, "Source Code")
    set_font(code.font, size=10)
    code.paragraph_format.line_spacing = 1.0
    code.paragraph_format.space_after = Pt(0)
    code.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    vc = style_for(doc, "Verbatim Char", WD_STYLE_TYPE.CHARACTER)
    vc.font.name = "Consolas"
    vc.font.size = Pt(10)

    for name in ["Normal", "Body Text", "First Paragraph", "Compact", "Heading 1", "Heading 2",
                 "Heading 3", "Front Heading", "Title Main", "Figure Caption", "Table Caption",
                 "Listing Caption", "Reference", "Source Code", "Table", "Placeholder"]:
        try:
            tnr_style(doc.styles[name])
        except KeyError:
            pass


def configure_sections(doc):
    for s in doc.sections:
        s.page_width = Inches(PAGE_W)
        s.page_height = Inches(PAGE_H)
        s.left_margin = Inches(MARGIN_L)
        s.right_margin = Inches(MARGIN_R)
        s.top_margin = Inches(MARGIN_T)
        s.bottom_margin = Inches(MARGIN_B)
        s.header_distance = Inches(0.5)
        s.footer_distance = Inches(0.5)


def set_pgnum(sectPr, fmt, start=1):
    old = sectPr.find(qn("w:pgNumType"))
    if old is not None:
        sectPr.remove(old)
    el = OxmlElement("w:pgNumType")
    el.set(qn("w:fmt"), fmt)
    el.set(qn("w:start"), str(start))
    anchor = sectPr.find(qn("w:cols"))
    if anchor is None:
        anchor = sectPr.find(qn("w:docGrid"))
    if anchor is not None:
        anchor.addprevious(el)
    else:
        sectPr.append(el)


def add_field_runs(paragraph, instr, placeholder=""):
    def run_with(child):
        r = OxmlElement("w:r")
        r.append(child)
        paragraph._p.append(r)
        return r
    fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "begin"); run_with(fc)
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = " %s " % instr
    run_with(it)
    fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "separate"); run_with(fc)
    t = OxmlElement("w:t"); t.text = placeholder; t.set(qn("xml:space"), "preserve"); run_with(t)
    fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "end"); run_with(fc)


def insert_section_breaks(doc):
    body = doc.element.body
    body_sect = body.find(qn("w:sectPr"))
    for p in list(body.iter(qn("w:p"))):
        text = "".join(t.text or "" for t in p.iter(qn("w:t")))
        if text.strip() == "@@SECTION_BREAK@@":
            for r in p.findall(qn("w:r")):
                p.remove(r)
            pPr = p.find(qn("w:pPr"))
            if pPr is None:
                pPr = OxmlElement("w:pPr")
                p.insert(0, pPr)
            pPr.append(copy.deepcopy(body_sect))


def replace_toc_markers(doc):
    markers = {
        "@@TOC_CHAPTERS@@": 'TOC \\o "1-3" \\h \\z \\u',
        "@@TOC_FIGURES@@": 'TOC \\h \\z \\t "Figure Caption,1"',
        "@@TOC_TABLES@@": 'TOC \\h \\z \\t "Table Caption,1"',
    }
    for p in doc.paragraphs:
        text = p.text.strip()
        if text in markers:
            for r in list(p._p.findall(qn("w:r"))):
                p._p.remove(r)
            add_field_runs(p, markers[text], "Right-click and choose Update Field to show the entries.")
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)


def set_footers(doc):
    secs = doc.sections
    f0 = secs[0].footer
    f0.is_linked_to_previous = False
    for idx in (1, 2):
        ft = secs[idx].footer
        ft.is_linked_to_previous = False
        p = ft.paragraphs[0]
        for r in list(p._p.findall(qn("w:r"))):
            p._p.remove(r)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_field_runs(p, "PAGE", "1")
        for r in p._p.findall(qn("w:r")):
            rpr = OxmlElement("w:rPr")
            sz = OxmlElement("w:sz"); sz.set(qn("w:val"), "24"); rpr.append(sz)
            rf = OxmlElement("w:rFonts")
            for a in ("w:ascii", "w:hAnsi", "w:cs"):
                rf.set(qn(a), FONT)
            rpr.insert(0, rf)
            r.insert(0, rpr)
    set_pgnum(secs[1]._sectPr, "lowerRoman", 1)
    set_pgnum(secs[2]._sectPr, "decimal", 1)


def _text_of(p):
    return "".join(t.text or "" for t in p.iter(qn("w:t")))


def fix_equations(doc, numbers):
    """Turn each display equation into an inline OMML equation with its number at the right margin."""
    body = doc.element.body
    paras = [p for p in body.iter(qn("w:p")) if p.find(".//" + qn("m:oMathPara")) is not None]
    if len(paras) != len(numbers):
        print("WARNING: %d display equations in the document, %d numbers in the source" % (len(paras), len(numbers)))
    for i, p in enumerate(paras):
        omp = p.find(".//" + qn("m:oMathPara"))
        omaths = omp.findall(qn("m:oMath"))
        parent = omp.getparent()
        idx = list(parent).index(omp)
        parent.remove(omp)
        for k, om in enumerate(omaths):
            parent.insert(idx + k, om)
        # Remove spacing that Pandoc gives display maths.
        pPr = p.find(qn("w:pPr"))
        if pPr is None:
            pPr = OxmlElement("w:pPr"); p.insert(0, pPr)
        for old in pPr.findall(qn("w:tabs")):
            pPr.remove(old)
        tabs = OxmlElement("w:tabs")
        for val, pos in (("center", 2.885), ("right", TEXT_W_IN)):
            t = OxmlElement("w:tab"); t.set(qn("w:val"), val); t.set(qn("w:pos"), str(int(pos * 1440)))
            tabs.append(t)
        pPr.insert(0, tabs)
        sp = pPr.find(qn("w:spacing"))
        if sp is None:
            sp = OxmlElement("w:spacing"); pPr.append(sp)
        sp.set(qn("w:before"), "120"); sp.set(qn("w:after"), "120"); sp.set(qn("w:line"), "240"); sp.set(qn("w:lineRule"), "auto")
        jc = pPr.find(qn("w:jc"))
        if jc is not None:
            pPr.remove(jc)
        # tab, equation, tab, number
        first = OxmlElement("w:r"); first.append(OxmlElement("w:tab"))
        p.insert(list(p).index(omaths[0]) if omaths else len(p), first)
        num = numbers[i] if i < len(numbers) else None
        last = OxmlElement("w:r"); last.append(OxmlElement("w:tab"))
        p.append(last)
        if num:
            r = OxmlElement("w:r")
            rpr = OxmlElement("w:rPr")
            rf = OxmlElement("w:rFonts")
            for a in ("w:ascii", "w:hAnsi", "w:cs"):
                rf.set(qn(a), FONT)
            rpr.append(rf)
            sz = OxmlElement("w:sz"); sz.set(qn("w:val"), "24"); rpr.append(sz)
            r.append(rpr)
            t = OxmlElement("w:t"); t.text = "(%s)" % num; t.set(qn("xml:space"), "preserve")
            r.append(t)
            p.append(r)


def fix_images(doc, warnings):
    max_w = Inches(TEXT_W_IN)
    max_h = Inches(TEXT_H_IN - 1.4)
    for shape in doc.inline_shapes:
        w, h = shape.width, shape.height
        scale = min(1.0, max_w / w, max_h / h)
        shape.width = int(w * scale)
        shape.height = int(h * scale)
        blip = shape._inline.graphic.graphicData.pic.blipFill.blip
        rid = blip.embed
        blob = doc.part.related_parts[rid].blob
        px_w, px_h = Image.open(io.BytesIO(blob)).size
        dpi = px_w / (shape.width / 914400)
        if dpi < 200:
            warnings.append("low resolution image: %.0f dpi at print size" % dpi)
        p = shape._inline.getparent().getparent().getparent()  # w:p
        pPr = p.find(qn("w:pPr"))
        if pPr is None:
            pPr = OxmlElement("w:pPr"); p.insert(0, pPr)
        jc = OxmlElement("w:jc"); jc.set(qn("w:val"), "center")
        for old in pPr.findall(qn("w:jc")):
            pPr.remove(old)
        pPr.append(jc)
        kn = OxmlElement("w:keepNext")
        pPr.insert(0, kn)


def cell_paragraph_format(cell):
    for p in cell.paragraphs:
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        for r in p.runs:
            r.font.size = Pt(10)
            r.font.name = FONT


def set_borders(tbl_el, on):
    tblPr = tbl_el.find(qn("w:tblPr"))
    old = tblPr.find(qn("w:tblBorders"))
    if old is not None:
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:" + edge)
        if on:
            el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "4"); el.set(qn("w:space"), "0"); el.set(qn("w:color"), "000000")
        else:
            el.set(qn("w:val"), "nil")
        borders.append(el)
    tblPr.append(borders)


def fix_tables(doc):
    total_twips = int(TEXT_W_IN * 1440)
    for table in doc.tables:
        tbl = table._tbl
        tblPr = tbl.find(qn("w:tblPr"))
        for el in tblPr.findall(qn("w:tblW")):
            tblPr.remove(el)
        tw = OxmlElement("w:tblW"); tw.set(qn("w:w"), str(total_twips)); tw.set(qn("w:type"), "dxa")
        tblPr.append(tw)
        lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
        ncols = len(table.columns)
        weights = [0.0] * ncols
        longest = [0] * ncols
        for row in table.rows:
            for ci, cell in enumerate(row.cells[:ncols]):
                txt = cell.text
                weights[ci] = max(weights[ci], min(60, max(6, len(txt))))
                for word in txt.split():
                    longest[ci] = max(longest[ci], len(word))
        mins = []
        for ci in range(ncols):
            inches = max(0.5, 0.25 + 0.085 * longest[ci])
            mins.append(int(inches * 1440))
        if sum(mins) > total_twips:
            scale = total_twips / sum(mins)
            mins = [int(m * scale) for m in mins]
        spare = total_twips - sum(mins)
        wsum = sum(weights) or 1
        widths = [mins[ci] + int(spare * weights[ci] / wsum) for ci in range(ncols)]
        widths[-1] += total_twips - sum(widths)
        grid = tbl.find(qn("w:tblGrid"))
        if grid is not None:
            for gc, wv in zip(grid.findall(qn("w:gridCol")), widths):
                gc.set(qn("w:w"), str(wv))
        for ri, row in enumerate(table.rows):
            trPr = row._tr.get_or_add_trPr()
            if trPr.find(qn("w:cantSplit")) is None:
                trPr.append(OxmlElement("w:cantSplit"))  # a row never breaks across two pages
            if ri == 0 and trPr.find(qn("w:tblHeader")) is None:
                trPr.append(OxmlElement("w:tblHeader"))  # the header repeats on each page of the table
            for ci, cell in enumerate(row.cells[:ncols]):
                cell.width = Emu(widths[ci] * 635)
                cell_paragraph_format(cell)
                if ri == 0:
                    for hp in cell.paragraphs:
                        hp.paragraph_format.keep_with_next = True  # the header stays with the first body row
        for r in table.rows[0].cells:
            for p in r.paragraphs:
                for run in p.runs:
                    run.bold = True
        trPr = table.rows[0]._tr.get_or_add_trPr()
        hdr = OxmlElement("w:tblHeader"); trPr.append(hdr)
        first = table.rows[0].cells[0].text.strip()
        no_borders = first == "Guide"
        set_borders(tbl, not no_borders)


def fix_code(doc):
    for p in doc.paragraphs:
        if p.style is None or p.style.name != "Source Code":
            continue
        pf = p.paragraph_format
        pf.line_spacing = 1.0
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.left_indent = Inches(0.1)
        pf.right_indent = Inches(0.1)
        pf.keep_together = True
        for r in p.runs:
            r.font.name = "Consolas"
            r.font.size = Pt(10)
        pPr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "EFEFEF")
        pbdr = OxmlElement("w:pBdr")
        for edge in ("top", "left", "bottom", "right"):
            e = OxmlElement("w:" + edge)
            e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:space"), "4"); e.set(qn("w:color"), "9A9A9A")
            pbdr.append(e)
        pPr.append(pbdr)
        pPr.append(shd)


def highlight_placeholders(doc):
    count = 0
    for r in doc.element.body.iter(qn("w:r")):
        rpr = r.find(qn("w:rPr"))
        if rpr is None:
            continue
        rs = rpr.find(qn("w:rStyle"))
        if rs is not None and rs.get(qn("w:val")) == "Placeholder":
            hl = OxmlElement("w:highlight"); hl.set(qn("w:val"), "yellow")
            rpr.append(hl)
            count += 1
    return count


def fix_title_page(doc):
    collecting = True
    for p in doc.paragraphs:
        if p._p.find(".//" + qn("w:sectPr")) is not None:
            break
        if p.style is not None and p.style.name == "Title Main":
            continue
        if collecting:
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.line_spacing = 1.2
            p.paragraph_format.space_after = Pt(10)
            for r in p.runs:
                r.font.size = Pt(13)


def main():
    details = yaml.safe_load(read("details.yaml")) or {}
    md, numbers, ref_count = build_markdown(details)
    out1 = WORK / "stage1.docx"
    pandoc_convert(md, out1)
    doc = Document(str(out1))
    warnings = []
    tnr_defaults(doc)
    configure_styles(doc)
    configure_sections(doc)
    insert_section_breaks(doc)
    configure_sections(doc)
    replace_toc_markers(doc)
    set_footers(doc)
    fix_title_page(doc)
    fix_equations(doc, numbers)
    fix_images(doc, warnings)
    fix_tables(doc)
    fix_code(doc)
    paras = doc.paragraphs
    for idx, para in enumerate(paras):
        if para.text.startswith("Listing ") and (para.style is None or para.style.name != "Listing Caption"):
            para.paragraph_format.keep_with_next = True
            # The caption is followed by the "source location" sentence, then the code: keep all three together.
            if idx + 1 < len(paras) and paras[idx + 1].text.startswith("The source location"):
                paras[idx + 1].paragraph_format.keep_with_next = True
    n_ph = highlight_placeholders(doc)
    doc.save(str(WORK / "stage1_fixed.docx"))
    eq_count = sum(1 for n in numbers if n)
    print("equations:", len(numbers), "numbered:", eq_count)
    print("references:", ref_count)
    print("placeholder runs highlighted:", n_ph)
    print("sections:", len(doc.sections), "tables:", len(doc.tables), "images:", len(doc.inline_shapes))
    for w in warnings:
        print("WARN", w)


if __name__ == "__main__":
    sys.exit(main())
