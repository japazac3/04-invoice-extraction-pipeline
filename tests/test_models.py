from invoice_extractor.extract import fix_ocr_digits
from invoice_extractor.models import Invoice, LineItem


def make(**kw):
    base = dict(source_file="x.pdf", vendor="V", invoice_no="F001-1", date="2026-11-01", client="C",
                client_ruc="20123456789", subtotal=100.0, tax=18.0, total=118.0,
                items=[LineItem(description="a", qty=2, unit_price=50, amount=100)])
    return Invoice(**(base | kw))


def test_valid_invoice_is_ok():
    inv = make()
    inv.validate_amounts()
    assert inv.status == "OK"


def test_wrong_total_needs_review():
    inv = make(total=120.0)
    inv.validate_amounts()
    assert inv.status == "REVIEW" and any("total" in w for w in inv.warnings)


def test_line_math_and_ruc_checks():
    inv = make(client_ruc="12345", items=[LineItem(description="a", qty=3, unit_price=50, amount=100)])
    inv.validate_amounts()
    text = " ".join(inv.warnings)
    assert "Line 1" in text and "RUC" in text and "Sum of lines" not in text


def test_missing_fields_are_errors():
    inv = make(invoice_no=None, items=[])
    inv.validate_amounts()
    assert inv.status == "ERROR" and "Missing field: invoice_no" in inv.errors


def test_fix_ocr_digits():
    assert fix_ocr_digits("FO01-1O07") == "F001-1007"
    assert fix_ocr_digits("E001-311") == "E001-311"
