"""Create a realistic demo batch (all companies fictional):

* Vendor A invoices (table layout)
* Vendor B invoices (different layout, labels, date format)
* one SCANNED invoice (image-only PDF -> needs OCR)
* one invoice whose total was typed wrong  -> REVIEW
* one duplicate invoice number             -> REVIEW
* one document from an unknown vendor      -> ERROR
"""
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

import pdfplumber
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

random.seed(7)
OUT = Path(__file__).parent / "invoices"
OUT.mkdir(exist_ok=True)
CLIENTS = [("Constructora Altiplano SAC", "20601234567"), ("Inversiones Titicaca EIRL", "20456789012"),
           ("Obras del Sur SRL", "20123456789")]
ITEMS_A = [("Cement bag 42.5kg", 8.90), ("Steel rebar 1/2in", 12.40), ("Sand m3", 35.00),
           ("Brick unit", 0.45), ("Paint 4L", 22.00), ("PVC pipe 4in", 9.75)]
ITEMS_B = [("CE-001", "Cemento Sol 42.5kg", 29.90), ("FI-210", "Fierro corrugado 3/8", 24.50),
           ("LA-015", "Ladrillo King Kong", 1.10), ("TU-104", "Tubo PVC desague 4", 18.70)]
styles = getSampleStyleSheet()


def money(x: float) -> str:
    return f"{x:,.2f}"


def vendor_a(number: str, total_override: float | None = None) -> Path:
    client, ruc = random.choice(CLIENTS)
    issued = date(2026, 11, 1) + timedelta(days=random.randint(0, 40))
    lines = [(d, random.randint(1, 80), p) for d, p in random.sample(ITEMS_A, random.randint(2, 5))]
    sub = round(sum(q * p for _, q, p in lines), 2)
    tax = round(sub * 0.18, 2)
    total = total_override if total_override is not None else round(sub + tax, 2)
    path = OUT / f"A_{number}.pdf"
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    data = [["Description", "Qty", "Unit Price", "Amount"]]
    data += [[d, str(q), money(p), money(q * p)] for d, q, p in lines]
    data += [["", "", "Subtotal", money(sub)], ["", "", "IGV 18%", money(tax)], ["", "", "TOTAL", money(total)]]
    t = Table(data, colWidths=[220, 60, 90, 90])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3864")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("GRID", (0, 0), (-1, len(lines)), 0.5, colors.grey), ("ALIGN", (1, 1), (-1, -1), "RIGHT")]))
    doc.build([Paragraph("FERRETERIA EJEMPLO SAC - INVOICE", styles["Title"]),
               Paragraph(f"Invoice No: {number}", styles["Normal"]), Paragraph(f"Date: {issued}", styles["Normal"]),
               Paragraph(f"Client: {client}", styles["Normal"]), Paragraph(f"RUC: {ruc}", styles["Normal"]),
               Spacer(1, 14), t])
    return path


def vendor_b(number: str) -> Path:
    client, ruc = random.choice(CLIENTS)
    issued = date(2026, 11, 1) + timedelta(days=random.randint(0, 40))
    lines = [(random.randint(1, 50), c, d, p) for c, d, p in random.sample(ITEMS_B, random.randint(2, 4))]
    sub = round(sum(q * p for q, _, _, p in lines), 2)
    tax = round(sub * 0.18, 2)
    path = OUT / f"B_{number}.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for text, size in [("DISTRIBUIDORA ANDINA EIRL", 15), (f"Factura N° {number}", 11),
                       (f"Emisión: {issued:%d/%m/%Y}", 10), (f"Señores: {client}", 10), (f"RUC cliente: {ruc}", 10)]:
        c.setFont("Helvetica-Bold" if size > 11 else "Helvetica", size)
        c.drawString(50, y, text)
        y -= 22
    y -= 10
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Cant.   Código   Descripción                          P. Unit.     Importe")
    c.setFont("Helvetica", 10)
    for q, code, desc, p in lines:
        y -= 18
        c.drawString(50, y, f"{q}   {code}   {desc}   {money(p)}   {money(q * p)}")
    y -= 30
    for label, val in [("Op. gravada", sub), ("IGV", tax), ("Importe total", sub + tax)]:
        c.drawString(330, y, f"{label}  S/ {money(val)}")
        y -= 16
    c.save()
    return path


def make_scanned(src: Path, dest: Path) -> None:
    """Rasterize a PDF to an image-only PDF, like a scanner would."""
    with pdfplumber.open(src) as pdf:
        img = pdf.pages[0].to_image(resolution=200).original.convert("L")
    img.save(dest, "PDF", resolution=200)
    src.unlink()


def unknown_vendor() -> Path:
    path = OUT / "X_unknown_vendor.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawString(50, 800, "ACME GLOBAL TRADING LTD - Proforma 7781 - Amount due USD 1,250.00")
    c.save()
    return path


if __name__ == "__main__":
    for old in OUT.glob("*.pdf"):
        old.unlink()
    for n in range(1001, 1006):
        vendor_a(f"F001-{n}")
    for n in range(311, 315):
        vendor_b(f"E001-{n}")
    vendor_a("F001-1006", total_override=999.99)                     # wrong total
    shutil.copy(OUT / "A_F001-1003.pdf", OUT / "A_F001-1003_copy.pdf")  # duplicate number
    make_scanned(vendor_a("F001-1007"), OUT / "A_F001-1007_scanned.pdf")
    unknown_vendor()
    print(f"{len(list(OUT.glob('*.pdf')))} PDFs in {OUT}")
