"""Certificate printing: a formal A4 page with a border, the school header, the details, the QR check, the school seal,
a date stamp and the headmaster's own signature, which the headmaster adds once in the portal."""
import base64
import io
import math
from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#1e3a5f")
MAROON = colors.HexColor("#7a1f2b")
INK = colors.HexColor("#283593")  # rubber-stamp blue
GOLD = colors.HexColor("#b8892b")

_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
_ORD = {1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth", 6: "Sixth", 7: "Seventh", 8: "Eighth", 9: "Ninth",
        10: "Tenth", 11: "Eleventh", 12: "Twelfth", 13: "Thirteenth", 14: "Fourteenth", 15: "Fifteenth", 16: "Sixteenth",
        17: "Seventeenth", 18: "Eighteenth", 19: "Nineteenth", 20: "Twentieth", 30: "Thirtieth"}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")).strip()
    if n < 1000:
        return _ONES[n // 100] + " Hundred" + (" " + _words(n % 100) if n % 100 else "")
    return _words(n // 1000) + " Thousand" + (" " + _words(n % 1000) if n % 1000 else "")


def date_in_words(d: date | None) -> str:
    if not d:
        return "—"
    day = _ORD.get(d.day) or (_TENS[d.day // 10] + "-" + _ORD[d.day % 10])
    return f"{day} {_MONTHS[d.month - 1]} {_words(d.year)}"


def fmt(d) -> str:
    return d.strftime("%d-%m-%Y") if d else "—"


class Seal(Flowable):
    """A round school seal: the school's name around the edge and the village in the middle, in stamp ink."""

    def __init__(self, top: str, bottom: str, middle: str, size=34 * mm):
        super().__init__()
        self.top, self.bottom, self.middle, self.size = top.upper(), bottom.upper(), middle.upper(), size
        self.width = self.height = size

    def _arc_text(self, c, text, radius, start_deg, end_deg, inward: bool):
        n = len(text)
        if n == 0:
            return
        step = (end_deg - start_deg) / max(n - 1, 1)
        for i, ch in enumerate(text):
            a = math.radians(start_deg + step * i)
            c.saveState()
            c.translate(radius * math.cos(a), radius * math.sin(a))
            c.rotate(math.degrees(a) - 90 if inward else math.degrees(a) + 90)
            c.drawCentredString(0, 0, ch)
            c.restoreState()

    def draw(self):
        c, r = self.canv, self.size / 2
        c.saveState()
        c.translate(r, r)
        c.rotate(-8)
        c.setStrokeColor(INK)
        c.setFillColor(INK)
        c.setLineWidth(1.6)
        c.circle(0, 0, r - 1, stroke=1, fill=0)
        c.setLineWidth(0.7)
        c.circle(0, 0, r - 3.2, stroke=1, fill=0)
        c.circle(0, 0, r * 0.52, stroke=1, fill=0)
        c.setFont("Helvetica-Bold", 6.6)
        # top text runs left to right across the top; bottom text reads upright along the bottom
        self._arc_text(c, self.top, r * 0.72, 160, 20, inward=True)
        self._arc_text(c, self.bottom, r * 0.80, 218, 322, inward=False)
        c.setFont("Helvetica-Bold", 5.6)
        for x in (-r * 0.76, r * 0.76):
            c.drawCentredString(x, -2, "*")
        c.setFont("Helvetica-Bold", 6.4)
        words = self.middle.split()
        lines = [" ".join(words[: (len(words) + 1) // 2]), " ".join(words[(len(words) + 1) // 2:])] if len(self.middle) > 11 else [self.middle]
        y0 = 1.5 if len(lines) == 1 else 3.6
        for i, ln in enumerate(l for l in lines if l):
            c.drawCentredString(0, y0 - i * 7.2 - 2, ln)
        c.restoreState()


class DateStamp(Flowable):
    """An office date stamp: the school's short name, the date in large figures and the word ISSUED."""

    def __init__(self, d: date, label: str, width=34 * mm, height=17 * mm):
        super().__init__()
        self.d, self.label, self.width, self.height = d, label.upper(), width, height

    def draw(self):
        c = self.canv
        c.saveState()
        c.translate(self.width / 2, self.height / 2)
        c.rotate(4)
        w, h = self.width - 2, self.height - 2
        c.setStrokeColor(MAROON)
        c.setFillColor(MAROON)
        c.setLineWidth(1.3)
        c.roundRect(-w / 2, -h / 2, w, h, 3, stroke=1, fill=0)
        c.setLineWidth(0.5)
        c.roundRect(-w / 2 + 1.6, -h / 2 + 1.6, w - 3.2, h - 3.2, 2, stroke=1, fill=0)
        c.setFont("Helvetica-Bold", 5.6)
        c.drawCentredString(0, h / 2 - 7, self.label)
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(0, -3.5, self.d.strftime("%d %b %Y").upper())
        c.setFont("Helvetica-Bold", 5.6)
        c.drawCentredString(0, -h / 2 + 4, "ISSUED")
        c.restoreState()


def _logo_path() -> Path | None:
    root = Path(__file__).resolve().parents[3] / "frontend"
    for p in (root / "dist" / "icon-512.png", root / "public" / "icon-512.png"):
        if p.exists():
            return p
    return None


def signature_image(data_url: str | None, width=44 * mm, max_h=17 * mm):
    if not data_url or "," not in data_url:
        return None
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1])
        from reportlab.lib.utils import ImageReader
        ir = ImageReader(io.BytesIO(raw))
        iw, ih = ir.getSize()
        w, h = width, width * ih / iw
        if h > max_h:
            w, h = w * max_h / h, max_h
        return Image(io.BytesIO(raw), width=w, height=h)
    except Exception:  # a damaged image should not stop printing; the signature line still shows
        return None


def _border(canvas, doc):
    w, h = A4
    canvas.saveState()
    canvas.setStrokeColor(NAVY)
    canvas.setLineWidth(2.4)
    canvas.rect(8 * mm, 8 * mm, w - 16 * mm, h - 16 * mm)
    canvas.setStrokeColor(GOLD)
    canvas.setLineWidth(0.8)
    canvas.rect(10.5 * mm, 10.5 * mm, w - 21 * mm, h - 21 * mm)
    canvas.setFillColor(GOLD)
    for x, y in ((10.5, 10.5), (w / mm - 10.5, 10.5), (10.5, h / mm - 10.5), (w / mm - 10.5, h / mm - 10.5)):
        canvas.circle(x * mm, y * mm, 1.3 * mm, stroke=0, fill=1)
    if getattr(doc, "cancelled", False):
        canvas.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.18))
        canvas.setFont("Helvetica-Bold", 90)
        canvas.translate(w / 2, h / 2)
        canvas.rotate(40)
        canvas.drawCentredString(0, -30, "CANCELLED")
    canvas.restoreState()


def build_certificate(*, title: str, school: dict, serial: str, issued_on: date, admission_number: str, body_html: str | None,
                      rows: list[tuple[str, str]] | None, qr_url: str, signer: dict | None, cancelled: bool) -> io.BytesIO:
    """school: name, tagline, address, phone, email, udise. signer: name, signed_on, image (data URL)."""
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    st_name = ParagraphStyle("n", fontName="Times-Bold", fontSize=22, leading=26, textColor=NAVY, alignment=TA_CENTER)
    st_tag = ParagraphStyle("t", fontName="Helvetica-Oblique", fontSize=8.5, leading=11, textColor=MAROON, alignment=TA_CENTER)
    st_addr = ParagraphStyle("a", fontName="Helvetica", fontSize=8.5, leading=11, textColor=colors.HexColor("#333333"), alignment=TA_CENTER)
    st_title = ParagraphStyle("ti", fontName="Times-Bold", fontSize=17, leading=20, textColor=colors.white, alignment=TA_CENTER)
    st_meta = ParagraphStyle("m", fontName="Helvetica", fontSize=9.5, leading=13)
    st_body = ParagraphStyle("b", fontName="Times-Roman", fontSize=13, leading=22, alignment=TA_JUSTIFY, firstLineIndent=14 * mm)
    st_cell = ParagraphStyle("c", fontName="Times-Roman", fontSize=10.5, leading=13)
    st_cellb = ParagraphStyle("cb", fontName="Times-Bold", fontSize=10.5, leading=13)
    st_small = ParagraphStyle("s", fontName="Helvetica", fontSize=7.2, leading=9, alignment=TA_CENTER, textColor=colors.HexColor("#444444"))
    st_sig = ParagraphStyle("sg", fontName="Helvetica-Bold", fontSize=9.5, leading=12, alignment=TA_CENTER)

    logo = _logo_path()
    logo_img = Image(str(logo), width=22 * mm, height=22 * mm) if logo else Spacer(22 * mm, 22 * mm)
    head_mid = [Paragraph(school["name"].upper(), st_name)]
    if school.get("tagline"):
        head_mid.append(Paragraph(school["tagline"], st_tag))
    head_mid.append(Paragraph(school.get("address", ""), st_addr))
    contact = " · ".join(x for x in [f"Phone: {school['phone']}" if school.get("phone") else "",
                                     f"Email: {school['email']}" if school.get("email") else ""] if x)
    if contact:
        head_mid.append(Paragraph(contact, st_addr))
    if school.get("udise"):
        head_mid.append(Paragraph(f"UDISE Code: {school['udise']}", st_addr))
    head = Table([[logo_img, head_mid, Spacer(22 * mm, 22 * mm)]], colWidths=[26 * mm, 128 * mm, 26 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (1, 0), (1, 0), "CENTER")]))
    rule = Table([[""]], colWidths=[180 * mm], rowHeights=[1.6 * mm])
    rule.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 2, MAROON), ("LINEBELOW", (0, 0), (-1, 0), 0.6, GOLD)]))
    banner = Table([[Paragraph(title.upper(), st_title)]], colWidths=[110 * mm], rowHeights=[11 * mm])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                ("ROUNDEDCORNERS", [5, 5, 5, 5])]))
    meta = Table([[Paragraph(f"Certificate No.: <b>{serial}</b>", st_meta), Paragraph(f"Admission No.: <b>{admission_number or '—'}</b>", st_meta),
                   Paragraph(f"Date: <b>{fmt(issued_on)}</b>", st_meta)]], colWidths=[66 * mm, 62 * mm, 52 * mm])
    meta.setStyle(TableStyle([("ALIGN", (2, 0), (2, 0), "RIGHT"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))

    story = [head, rule, Spacer(1, 5 * mm), banner, Spacer(1, 5 * mm), meta, Spacer(1, 5 * mm)]
    if body_html:
        story += [Paragraph("<b>TO WHOM IT MAY CONCERN</b>", ParagraphStyle("tw", parent=st_body, alignment=TA_CENTER, firstLineIndent=0,
                                                                            fontName="Times-Bold")), Spacer(1, 3 * mm),
                  Paragraph(body_html, st_body), Spacer(1, 4 * mm)]
    if rows:
        data = [[Paragraph(f"{i}.", st_cell), Paragraph(k, st_cell), Paragraph(":", st_cell), Paragraph(v or "—", st_cellb)]
                for i, (k, v) in enumerate(rows, 1)]
        t = Table(data, colWidths=[9 * mm, 82 * mm, 5 * mm, 84 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#c9c9c9")),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        story += [t, Spacer(1, 4 * mm)]

    w = QrCodeWidget(qr_url)
    b = w.getBounds()
    size = 25 * mm
    qr = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    qr.add(w)
    qr_cell = [qr, Paragraph("Scan to check that this certificate is genuine", st_small)]
    seal = Seal(school["name"], school.get("seal_bottom") or school.get("village") or "Bantumilli", "Head Master")
    stamp_cell = Table([[seal, DateStamp(issued_on, school.get("short") or school["name"])]], colWidths=[36 * mm, 36 * mm])
    stamp_cell.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    sig_cell: list = []
    img = signature_image((signer or {}).get("image"))
    sig_cell.append(img or Spacer(1, 15 * mm))
    sig_cell += [Paragraph("______________________", st_sig), Paragraph("HEADMASTER", st_sig)]
    if signer:
        sig_cell.append(Paragraph(signer["name"], ParagraphStyle("sn", parent=st_sig, fontName="Helvetica", fontSize=9)))
        sig_cell.append(Paragraph(f"Digitally signed by Headmaster {signer['name']} on {fmt(signer['signed_on'])}", st_small))
    foot = Table([[qr_cell, stamp_cell, sig_cell]], colWidths=[40 * mm, 76 * mm, 64 * mm])
    foot.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story += [Spacer(1, 6 * mm), foot, Spacer(1, 5 * mm),
              Paragraph(f"This certificate is printed by the school office and signed digitally. Anyone can check it by scanning the QR code "
                        f"or opening {qr_url}", st_small)]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=14 * mm,
                            title=f"{title} {serial}", author=school["name"])
    doc.cancelled = cancelled
    doc.build(story, onFirstPage=_border, onLaterPages=_border)
    buf.seek(0)
    return buf


def clean_signature(raw: bytes) -> bytes:
    """Make the paper white see-through, trim the edges and keep a sensible size, so the signature sits on the certificate."""
    from PIL import Image as PImage, ImageOps
    im = PImage.open(io.BytesIO(raw))
    im = ImageOps.exif_transpose(im).convert("RGBA")
    im.thumbnail((900, 900))
    gray = im.convert("L")
    # anything lighter than the paper threshold becomes transparent; the ink keeps its darkness
    px, gp = im.load(), gray.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            g = gp[x, y]
            r, gg, b, a = px[x, y]
            if a < 20 or g > 175:
                px[x, y] = (0, 0, 0, 0)
            else:
                px[x, y] = (20, 30, 90, min(a, 255 - int(g * 0.6)))
    box = im.getbbox()
    if not box:
        raise ValueError("No signature could be seen in the picture. Sign in dark ink on white paper and try again.")
    im = im.crop(box)
    im.thumbnail((900, 320))
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()
