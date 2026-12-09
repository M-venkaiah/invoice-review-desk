"""Builds the sample invoices in sample_invoices/.

Run:  python make_samples.py
I wrote these myself, so they are friendlier to the reader than real supplier
invoices. See VERIFICATION_LOG.md for what that means.
"""
import random
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path("sample_invoices")
OUT.mkdir(exist_ok=True)
W, H = A4


def table(c, y, rows, sym, x=(50, 330, 400, 480)):
    c.setFont("Helvetica-Bold", 10)
    for xx, h in zip(x, ("Description", "Qty", "Unit price", "Amount")):
        c.drawString(xx, y, h)
    c.setFont("Helvetica", 10)
    for desc, q, u, a in rows:
        y -= 18
        c.drawString(x[0], y, desc)
        c.drawString(x[1], y, f"{q:g}")
        c.drawString(x[2], y, f"{sym}{u:,.2f}")
        c.drawString(x[3], y, f"{sym}{a:,.2f}")
    return y


def totals(c, y, lines):
    c.setFont("Helvetica", 10)
    for label, value, bold in lines:
        y -= 18
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 10)
        c.drawString(380, y, label)
        c.drawString(480, y, value)


def pdf(name, draw):
    c = canvas.Canvas(str(OUT / name), pagesize=A4)
    draw(c)
    c.save()


# 01 clean invoice
def inv01(c):
    c.setFont("Helvetica-Bold", 20); c.drawString(50, H - 60, "NORTHWIND SUPPLIES")
    c.setFont("Helvetica", 10); c.drawString(50, H - 78, "12 Mill Road, Springfield")
    c.setFont("Helvetica-Bold", 14); c.drawString(400, H - 60, "INVOICE")
    c.setFont("Helvetica", 10)
    c.drawString(350, H - 85, "Invoice Number: NW-104")
    c.drawString(350, H - 100, "Invoice Date: 2026-11-01")
    c.drawString(350, H - 115, "Due Date: 2026-12-01")
    c.drawString(50, H - 140, "Bill to: Springfield City Council, Accounts Payable")
    y = table(c, H - 200, [("Printer paper A4", 2, 50, 100), ("Stapler", 1, 25, 25)], "$")
    totals(c, y - 10, [("Subtotal", "$125.00", False), ("Tax (10%)", "$12.50", False), ("Grand Total", "$137.50", True)])
pdf("01_clean_invoice.pdf", inv01)


# 02 total does not add up (subtotal 200 + tax 20 = 220, invoice says 250)
def inv02(c):
    c.setFont("Helvetica-Bold", 18); c.drawString(50, H - 60, "City Office Goods")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 90, "Invoice Number: COG-220")
    c.drawString(50, H - 105, "Invoice Date: 2026-11-02")
    c.drawString(50, H - 120, "Due Date: 2026-12-02")
    y = table(c, H - 180, [("Desk lamp", 3, 40, 120), ("Chair mat", 2, 40, 80)], "$")
    totals(c, y - 10, [("Subtotal", "$200.00", False), ("Tax (10%)", "$20.00", False), ("Grand Total", "$250.00", True)])
pdf("02_total_mismatch.pdf", inv02)


# 03 missing fields: no invoice number, no date, no line detail
def inv03(c):
    c.setFont("Helvetica-Bold", 18); c.drawString(50, H - 60, "Bright Star Services")
    c.setFont("Helvetica", 12); c.drawString(50, H - 90, "Invoice")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 130, "Service fee")
    c.drawString(350, H - 160, "Amount due $480.00")
pdf("03_missing_fields.pdf", inv03)


# 04 same invoice as 01, re-sent as a REMINDER with different layout/number format
def inv04(c):
    c.setFont("Helvetica-Bold", 16); c.drawString(50, H - 60, "Northwind Supplies Ltd")
    c.setFont("Helvetica-Bold", 12); c.drawString(50, H - 85, "REMINDER - PAYMENT OVERDUE")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 115, "Invoice No. NW 104")
    c.drawString(50, H - 130, "Date of issue: 1 November 2026")
    y = table(c, H - 190, [("Printer paper A4", 2, 50, 100), ("Stapler", 1, 25, 25)], "$")
    totals(c, y - 10, [("Sub-total", "$125.00", False), ("VAT @10%", "$12.50", False), ("Amount payable", "$137.50", True)])
pdf("04_duplicate_reminder.pdf", inv04)


# 06 credit note
def inv06(c):
    c.setFont("Helvetica-Bold", 18); c.drawString(50, H - 60, "Green Valley Cleaning")
    c.setFont("Helvetica-Bold", 14); c.drawString(50, H - 90, "CREDIT NOTE")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 115, "Credit note number: CN-5521")
    c.drawString(50, H - 130, "Date: 2026-11-10")
    c.drawString(50, H - 160, "Refund for cancelled service on invoice GV-2201")
    totals(c, H - 190, [("Subtotal", "-$150.00", False), ("Tax", "$0.00", False), ("Total", "-$150.00", True)])
pdf("06_credit_note.pdf", inv06)


# 07 different layout; subtotal and total add up, but one LINE is wrong (1 x 35.00 shown as 45.00)
def inv07(c):
    c.setFont("Helvetica-Bold", 16); c.drawString(50, H - 60, "Supplier: Harbour Print & Design")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 90, "Invoice reference: HPD/2026/0412")
    c.drawString(50, H - 105, "Issued: 14 November 2026")
    c.drawString(50, H - 120, "Payment due: 14 December 2026")
    y = table(c, H - 180, [("Banner printing", 4, 75, 300), ("Flyers (500)", 500, 0.40, 200), ("Delivery", 1, 35, 45)], "£")
    totals(c, y - 10, [("Subtotal", "£545.00", False), ("VAT 20%", "£109.00", False), ("Amount payable", "£654.00", True)])
pdf("07_line_item_error.pdf", inv07)


# 05 messy scan: rendered as an image, rotated, blurred and noisy
def scan05():
    random.seed(7)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    f = lambda s: ImageFont.truetype(font_path, s) if Path(font_path).exists() else ImageFont.load_default()
    img = Image.new("L", (1240, 1000), 245)
    d = ImageDraw.Draw(img)
    d.text((60, 50), "ACME STATIONERY", font=f(44), fill=30)
    rows = [("Invoice No: A-771", 140), ("Date: 03/04/2026", 185),
            ("Notebooks   15   30.00   450.00", 275),
            ("Pens box   10   12.00   120.00", 320),
            ("Folders   6   21.67   130.02", 365),
            ("Sub-total   $700.02", 470), ("VAT 20%   $140.00", 515), ("Total due   $840.02", 560)]
    for text, y in rows:
        d.text((60, y), text, font=f(30), fill=40)
    for _ in range(9000):  # heavy speckle noise
        x, y = random.randrange(1240), random.randrange(1000)
        d.point((x, y), fill=random.randrange(0, 160))
    for _ in range(25):    # dust / smudges
        x, y = random.randrange(1240), random.randrange(1000)
        d.ellipse((x, y, x + random.randrange(2, 7), y + random.randrange(2, 7)), fill=random.randrange(40, 140))
    img = img.rotate(2.6, expand=True, fillcolor=235).filter(ImageFilter.GaussianBlur(1.7))
    img = img.resize((int(img.width * 0.62), int(img.height * 0.62)))   # low-resolution scan
    img.save(OUT / "05_messy_scan.jpg", quality=28)   # heavy JPEG compression
scan05()
print("made", sorted(p.name for p in OUT.iterdir()))
