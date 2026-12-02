"""Render committed Markdown into the five-page architecture and one-page reflection.

Optional documentation tooling only: reportlab, and PyMuPDF for --render QA.
Neither dependency is needed by the consolidation program or its tests.
"""

from functools import partial
import html
from pathlib import Path
import re
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak

ROOT = Path(__file__).resolve().parent.parent
FONT, BOLD = "Helvetica", "Helvetica-Bold"
regular, bold = Path("C:/Windows/Fonts/segoeui.ttf"), Path("C:/Windows/Fonts/segoeuib.ttf")
if regular.exists() and bold.exists():
    pdfmetrics.registerFont(TTFont("Submission", str(regular)))
    pdfmetrics.registerFont(TTFont("Submission-Bold", str(bold)))
    pdfmetrics.registerFontFamily("Submission", normal="Submission", bold="Submission-Bold", italic="Submission", boldItalic="Submission-Bold")
    FONT, BOLD = "Submission", "Submission-Bold"

styles = {
    "title": ParagraphStyle("Title", fontName=BOLD, fontSize=21, leading=26, spaceAfter=9, textColor=colors.HexColor("#152F3F")),
    "heading": ParagraphStyle("Heading", fontName=BOLD, fontSize=15, leading=20, spaceBefore=9, spaceAfter=10, textColor=colors.HexColor("#152F3F")),
    "body": ParagraphStyle("Body", fontName=FONT, fontSize=10.4, leading=15.5, spaceAfter=10, alignment=TA_LEFT, textColor=colors.HexColor("#263640")),
    "meta": ParagraphStyle("Meta", fontName=FONT, fontSize=9, leading=13, spaceAfter=17, textColor=colors.HexColor("#52636D")),
}


def inline(text):
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r'<font name="Courier" size="9">\1</font>', text)
    return text


def paragraphs(lines):
    story, pending = [], []

    def flush():
        if pending:
            story.append(Paragraph(inline(" ".join(pending)), styles["body"]))
            pending.clear()

    for line in lines:
        if not line.strip():
            flush()
        elif line.startswith("# "):
            flush()
            story.append(Paragraph(inline(line[2:]), styles["title"]))
        elif line.startswith("## "):
            flush()
            story.append(Paragraph(inline(line[3:]), styles["heading"]))
        elif re.match(r"\d+\. ", line) or line.startswith("- "):
            flush()
            story.append(Paragraph(inline(line), styles["body"]))
        else:
            pending.append(line)
    flush()
    return story


def footer(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setStrokeColor(colors.HexColor("#C7D2D9"))
    canvas.line(48, height - 40, width - 48, height - 40)
    canvas.setFont(FONT, 8)
    canvas.setFillColor(colors.HexColor("#52636D"))
    canvas.drawString(48, height - 29, "NORTHWIND  /  NWG-D0BC")
    canvas.drawString(48, 28, "Vaibhav Chauhan  |  AI-assisted submission")
    canvas.drawRightString(width - 48, 28, str(doc.page))
    canvas.restoreState()


def render(name, split_sections):
    lines = (ROOT / f"{name}.md").read_text(encoding="utf-8").splitlines()
    story = []
    if split_sections:
        groups, current = [], []
        for line in lines:
            if line.startswith("## ") and any(x.startswith("## ") for x in current):
                groups.append(current)
                current = []
            current.append(line)
        groups.append(current)
        for index, group in enumerate(groups):
            if index:
                story.append(PageBreak())
            story.extend(paragraphs(group))
    else:
        story = paragraphs(lines)
    path = ROOT / f"{name}.pdf"
    doc = SimpleDocTemplate(str(path), pagesize=A4, rightMargin=48, leftMargin=48, topMargin=54, bottomMargin=48,
                            title="Northwind " + name.title(), author="Vaibhav Chauhan", subject="NWG-D0BC assessment")
    doc.build(story, onFirstPage=footer, onLaterPages=footer, canvasmaker=partial(canvas.Canvas, invariant=1))
    print(path.name)


if __name__ == "__main__":
    render("ARCHITECTURE", True)
    render("REFLECTION", False)
    if "--render" in sys.argv:
        import fitz
        folder = ROOT / "tmp" / "pdf_qa"
        folder.mkdir(parents=True, exist_ok=True)
        for name, expected in [("ARCHITECTURE", 5), ("REFLECTION", 1)]:
            doc = fitz.open(ROOT / f"{name}.pdf")
            if len(doc) != expected:
                raise RuntimeError(f"{name}: expected {expected} pages, got {len(doc)}")
            for index, page in enumerate(doc, 1):
                page.get_pixmap(matrix=fitz.Matrix(1.35, 1.35)).save(folder / f"{name.lower()}-{index}.png")
            print(f"{name}: {len(doc)} pages; rendered every page for visual QA")
