"""python-docx helpers shared by the two reports: page setup, header/footer, headings, tables, figures, PDF export."""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

AUTHOR = '"<STUDIO PROJEKTIMI>" sh.p.k'
OK, NOK = "Po", "Jo"


def _field(par, code):
    run = par.add_run()
    for tag, text in (("begin", None), (None, code), ("separate", None), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def new_doc():
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    st.paragraph_format.space_after = Pt(4)
    for lvl, size in ((1, 13), (2, 11.5), (3, 10.5)):
        h = doc.styles[f"Heading {lvl}"]
        h.font.name, h.font.size, h.font.bold = "Calibri", Pt(size), True
        h.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
        h.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    hp = sec.header.paragraphs[0]
    hp.text = f"Projektoi: {AUTHOR}"
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.runs[0].font.size = Pt(8.5)
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _field(fp, "PAGE")
    return doc


def toc(doc):
    p = doc.add_paragraph()
    _field(p, 'TOC \\o "1-2" \\h \\z \\u')


def h(doc, text, level=1):
    return doc.add_heading(text, level=level)


def p(doc, text, bold=False, italic=False, size=None, align=None):
    par = doc.add_paragraph()
    run = par.add_run(text)
    run.bold, run.italic = bold, italic
    if size:
        run.font.size = Pt(size)
    if align == "center":
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align == "justify":
        par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return par


def bullets(doc, items):
    for it in items:
        doc.add_paragraph(it, style="List Bullet")


def note(doc, text):
    """Shaded remark box (one-cell table)."""
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    cell = t.rows[0].cells[0]
    cell.text = text
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), "FFF4CE")
    cell._tc.get_or_add_tcPr().append(shd)
    for r in cell.paragraphs[0].runs:
        r.font.size = Pt(9.5)
    doc.add_paragraph()


def table(doc, header, rows, widths=None, size=8.5, status_col=None):
    """Grid table; numbers are formatted by the caller. status_col: index of a Po/Jo column to colour."""
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, txt in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = str(txt)
        c.paragraphs[0].runs[0].bold = True
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:fill"), "DCE6F1")
        c._tc.get_or_add_tcPr().append(shd)
    for row in rows:
        cells = t.add_row().cells
        for i, txt in enumerate(row):
            cells[i].text = str(txt)
            if status_col is not None and i == status_col:
                run = cells[i].paragraphs[0].runs[0]
                run.bold = True
                run.font.color.rgb = RGBColor(0x1B, 0x7A, 0x2E) if txt == OK else RGBColor(0xB0, 0x1C, 0x1C)
    for row in t.rows:
        for i, c in enumerate(row.cells):
            for par in c.paragraphs:
                par.paragraph_format.space_after = Pt(0)
                for r in par.runs:
                    r.font.size = Pt(size)
            if widths:
                c.width = Cm(widths[i])
    doc.add_paragraph()
    return t


def fig(doc, path, caption, width=15.5):
    if not Path(path).exists():
        return
    doc.add_picture(str(path), width=Cm(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    p(doc, caption, italic=True, size=9, align="center")


def page_break(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def to_pdf(docx_path):
    """Open in Word, refresh the table of contents and fields, save .docx and export .pdf."""
    import comtypes.client
    docx_path = Path(docx_path).resolve()
    word = comtypes.client.CreateObject("Word.Application")
    word.Visible = False
    try:
        d = word.Documents.Open(str(docx_path))
        for i in range(1, d.TablesOfContents.Count + 1):
            d.TablesOfContents(i).Update()
        d.Fields.Update()
        d.Save()
        d.SaveAs2(str(docx_path.with_suffix(".pdf")), FileFormat=17)
        pages = d.ComputeStatistics(2)
        d.Close(False)
    finally:
        word.Quit()
    return pages


def yes(flag):
    return OK if flag else NOK


def f0(x):
    return f"{x:,.0f}".replace(",", " ")


def f1(x):
    return f"{x:,.1f}".replace(",", " ")


def f2(x):
    return f"{x:.2f}"


def f3(x):
    return f"{x:.3f}"
