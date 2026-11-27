"""PDF (reportlab) and DOCX (python-docx) rendering with the yellow/black/white theme."""
import io
import re
from xml.sax.saxutils import escape

import pathlib

LOGO = pathlib.Path(__file__).resolve().parent.parent / "assets" / "nitisphere-logo.png"
YELLOW, BLACK, GREY, LIGHT = "#FFC107", "#14171C", "#444444", "#F2F2F2"


def parse_body(body: str):
    """Yield (kind, text): p | b | h"""
    para = []
    for line in (body or "").splitlines():
        s = line.rstrip()
        if s.startswith("### "):
            if para: yield "p", " ".join(para); para = []
            yield "h", s[4:].strip()
        elif s.startswith("- "):
            if para: yield "p", " ".join(para); para = []
            yield "b", s[2:].strip()
        elif not s.strip():
            if para: yield "p", " ".join(para); para = []
        else:
            para.append(s.strip())
    if para:
        yield "p", " ".join(para)


def render_pdf(report: dict, project_meta: dict | None = None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (BaseDocTemplate, Frame, ListFlowable, ListItem, PageBreak, PageTemplate, Paragraph,
                                    Spacer, Table, TableStyle)
    buf = io.BytesIO()
    title = re.sub(r"[^\x00-ɏ]", "?", report.get("title", "RIA Report"))

    def decorate(canvas, doc):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(colors.HexColor(YELLOW)); canvas.rect(0, h - 12 * mm, w, 12 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor(BLACK)); canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(18 * mm, h - 8 * mm, "NitiSphere Intelligence")
        canvas.setFont("Helvetica", 8); canvas.drawRightString(w - 18 * mm, h - 8 * mm, title[:70])
        canvas.setFillColor(colors.HexColor(GREY)); canvas.setFont("Helvetica", 8)
        canvas.drawString(18 * mm, 10 * mm, "AI-assisted draft - requires expert review   |   NitiSphere Intelligence: Intelligence. Evidence. Impact.")
        canvas.drawRightString(w - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=22 * mm, bottomMargin=18 * mm,
                          title=title, author="NitiSphere Intelligence")
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")], onPage=decorate)])
    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=15, textColor=colors.HexColor(BLACK), spaceBefore=10, spaceAfter=6,
                        borderPadding=(3, 3, 3, 6), backColor=colors.HexColor(YELLOW))
    H2 = ParagraphStyle("H2", parent=ss["Heading3"], fontName="Helvetica-Bold", fontSize=11, textColor=colors.HexColor(BLACK), spaceBefore=8, spaceAfter=3)
    P = ParagraphStyle("P", parent=ss["BodyText"], fontSize=9.5, leading=13, textColor=colors.HexColor(BLACK), alignment=TA_LEFT, spaceAfter=4)
    CELL = ParagraphStyle("C", parent=P, fontSize=8, leading=10, spaceAfter=0)
    CELLH = ParagraphStyle("CH", parent=CELL, fontName="Helvetica-Bold")
    T = ParagraphStyle("T", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=24, leading=28, alignment=TA_LEFT, textColor=colors.HexColor(BLACK))
    from reportlab.platypus import Image as RLImage
    logo_story = []
    if LOGO.exists():
        iw, ih = 62 * mm, 62 * mm * 0.583
        logo_story = [RLImage(str(LOGO), width=iw, height=ih, hAlign="LEFT"), Spacer(1, 14 * mm)]
    story = logo_story + ([] if logo_story else [Spacer(1, 40 * mm)]) + [Paragraph(escape(title), T), Spacer(1, 4 * mm),
             Paragraph(escape(report.get("subtitle", "")), P), Spacer(1, 6 * mm)]
    if report.get("notice"):
        story.append(Table([[Paragraph(f"<b>{escape(report['notice'])}</b>", P)]], colWidths=[doc.width],
                           style=[("BOX", (0, 0), (-1, -1), 1, colors.red), ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF0F0"))]))
    story += [Spacer(1, 6 * mm), Paragraph(f"Generated: {escape(report.get('generated_at', '')[:19].replace('T', ' '))} UTC", P)]
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph("<b>Contents</b>", H2))
    for s in report["sections"]:
        story.append(Paragraph(f"{escape(s['id'][1:])}. {escape(s['title'])}", P))
    story.append(PageBreak())
    for s in report["sections"]:
        story.append(Paragraph(f"{escape(s['id'][1:])}. {escape(s['title'])}", H1))
        bullets = []

        def flush():
            nonlocal bullets
            if bullets:
                story.append(ListFlowable([ListItem(Paragraph(escape(b), P), leftIndent=10) for b in bullets], bulletType="bullet", start="•", leftIndent=12))
                bullets = []
        for kind, text in parse_body(s.get("body", "")):
            if kind == "b":
                bullets.append(text); continue
            flush()
            story.append(Paragraph(escape(text), H2 if kind == "h" else P))
        flush()
        for t in s.get("tables", []):
            story.append(Spacer(1, 3 * mm)); story.append(Paragraph(f"<i>{escape(t.get('caption', ''))}</i>", P))
            cols = t["columns"]
            data = [[Paragraph(escape(c), CELLH) for c in cols]] + [[Paragraph(escape(str(c))[:700], CELL) for c in (r + [""] * len(cols))[:len(cols)]] for r in t["rows"]]
            tb = Table(data, colWidths=[doc.width / len(cols)] * len(cols), repeatRows=1)
            tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(YELLOW)), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(LIGHT)])]))
            story.append(tb)
        story.append(Spacer(1, 4 * mm))
    doc.build(story)
    return buf.getvalue()


def render_docx(report: dict) -> bytes:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    d = docx.Document()
    st = d.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)

    def shade(cell, hexcolor):
        tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hexcolor.lstrip("#")); tcPr.append(sh)

    # footer with page number
    p = d.sections[0].footer.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run("NitiSphere Intelligence  |  AI-assisted draft - requires expert review   |   Page ")
    r = p.add_run()
    for t, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if t:
            e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), t)
        else:
            e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = txt
        r._r.append(e)

    if LOGO.exists():
        from docx.shared import Mm
        d.add_picture(str(LOGO), width=Mm(55))
    h = d.add_heading(report.get("title", "RIA Report"), 0)
    for run in h.runs: run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
    if report.get("subtitle"): d.add_paragraph(report["subtitle"])
    if report.get("notice"):
        pr = d.add_paragraph(); rr = pr.add_run(report["notice"]); rr.bold = True; rr.font.color.rgb = RGBColor(0xC0, 0, 0)
    d.add_paragraph(f"Generated: {report.get('generated_at', '')[:19].replace('T', ' ')} UTC")
    for s in report["sections"]:
        hh = d.add_heading(f"{s['id'][1:]}. {s['title']}", 1)
        for run in hh.runs: run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
        pPr = hh._p.get_or_add_pPr(); shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), "FFC107"); pPr.append(shd)
        for kind, text in parse_body(s.get("body", "")):
            if kind == "h": d.add_heading(text, 3)
            elif kind == "b": d.add_paragraph(text, style="List Bullet")
            else: d.add_paragraph(text)
        for t in s.get("tables", []):
            cap = d.add_paragraph(); cap.add_run(t.get("caption", "")).italic = True
            cols = t["columns"]
            tb = d.add_table(rows=1, cols=len(cols)); tb.style = "Table Grid"
            for i, c in enumerate(cols):
                cell = tb.rows[0].cells[i]; cell.text = ""; run = cell.paragraphs[0].add_run(c); run.bold = True; shade(cell, YELLOW)
            for row in t["rows"]:
                cells = tb.add_row().cells
                for i in range(len(cols)):
                    cells[i].text = str(row[i]) if i < len(row) else ""
                    for pp in cells[i].paragraphs:
                        for rn in pp.runs: rn.font.size = Pt(8.5)
    out = io.BytesIO(); d.save(out)
    return out.getvalue()
