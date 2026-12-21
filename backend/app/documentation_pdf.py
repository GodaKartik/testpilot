from io import BytesIO
import os
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, TTFError
from reportlab.platypus import CondPageBreak, Paragraph, SimpleDocTemplate, Spacer

from app.documentation_schemas import DocumentRead
from app.documentation_text import document_blocks


class PdfFontError(ValueError):
    pass


def pdf_fonts() -> tuple[str, str]:
    custom = os.getenv("TESTPILOT_PDF_FONT")
    if custom:
        bold = os.getenv("TESTPILOT_PDF_BOLD_FONT") or custom
        try:
            for name, path in (("TestPilotCustom", custom), ("TestPilotCustomBold", bold)):
                if not Path(path).is_file():
                    raise PdfFontError("The configured PDF font file was not found.")
                pdfmetrics.registerFont(TTFont(name, path))
        except (OSError, TTFError) as exc:
            raise PdfFontError("The configured PDF font must be a readable TrueType font.") from exc
        return "TestPilotCustom", "TestPilotCustomBold"
    fonts = Path(reportlab.__file__).parent / "fonts"
    if not (fonts / "Vera.ttf").exists() or not (fonts / "VeraBd.ttf").exists():
        return "Helvetica", "Helvetica-Bold"
    for name, file in (("TestPilotVera", "Vera.ttf"), ("TestPilotVeraBold", "VeraBd.ttf")):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
    return "TestPilotVera", "TestPilotVeraBold"


def check_pdf_text(text: str, font: str) -> None:
    face = pdfmetrics.getFont(font).face
    glyphs = getattr(face, "charToGlyph", None)
    missing = []
    for char in set(text):
        if char.isspace():
            continue
        if glyphs is not None:
            supported = bool(glyphs.get(ord(char)))
        else:
            try:
                char.encode("cp1252")
                supported = True
            except UnicodeEncodeError:
                supported = False
        if not supported:
            missing.append(f"U+{ord(char):04X}")
    if missing:
        raise PdfFontError("The PDF font lacks characters " + ", ".join(sorted(missing)[:5]) +
                           ". Configure TESTPILOT_PDF_FONT with a suitable TrueType font.")


def render_pdf(document: DocumentRead) -> bytes:
    regular, bold = pdf_fonts()
    ink, muted, accent = colors.HexColor("#25283d"), colors.HexColor("#62687b"), colors.HexColor("#5847bd")
    styles = {
        "title": ParagraphStyle("title", fontName=bold, fontSize=23, leading=29, textColor=ink,
                                spaceAfter=12, keepWithNext=True),
        "h1": ParagraphStyle("h1", fontName=bold, fontSize=16, leading=21, textColor=accent,
                             spaceBefore=17, spaceAfter=7, keepWithNext=True),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=13, leading=17, textColor=ink,
                             spaceBefore=13, spaceAfter=5, keepWithNext=True),
        "h3": ParagraphStyle("h3", fontName=bold, fontSize=11, leading=15, textColor=ink,
                             spaceBefore=9, spaceAfter=4, keepWithNext=True),
        "body": ParagraphStyle("body", fontName=regular, fontSize=9, leading=14, textColor=ink,
                               alignment=TA_LEFT, spaceAfter=5, splitLongWords=True),
        "meta": ParagraphStyle("meta", fontName=regular, fontSize=8, leading=12, textColor=muted,
                               spaceAfter=5, splitLongWords=True),
        "bullet": ParagraphStyle("bullet", fontName=regular, fontSize=9, leading=14, textColor=ink,
                                 leftIndent=12, spaceAfter=4, splitLongWords=True),
        "step": ParagraphStyle("step", fontName=regular, fontSize=9, leading=14, textColor=ink,
                               leftIndent=12, spaceAfter=4, splitLongWords=True),
    }
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=43, rightMargin=43, topMargin=58,
                            bottomMargin=48, title=document.title, author="TestPilot")
    story = []
    for kind, value in document_blocks(document):
        if kind == "h2":
            story.append(CondPageBreak(110))
        check_pdf_text(value, styles[kind].fontName)
        text = escape(value).replace("\n", "<br/>")
        if kind == "bullet":
            text = "• " + text
        story.append(Paragraph(text or " ", styles[kind]))
    story.append(Spacer(1, 4))

    def page_frame(canvas, _doc):
        width, height = A4
        canvas.setStrokeColor(accent)
        canvas.setLineWidth(1.2)
        canvas.line(43, height - 38, width - 43, height - 38)
        canvas.setFont(regular, 8)
        canvas.setFillColor(muted)
        canvas.drawString(43, height - 29, "TESTPILOT  |  TEST DOCUMENTATION")
        canvas.drawString(43, 27, "TestPilot")
        canvas.drawRightString(width - 43, 27, f"Page {canvas.getPageNumber()}")

    doc.build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    return output.getvalue()
