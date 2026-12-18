from collections import Counter

from invoice_extractor.extract import process_file
from invoice_extractor.pipeline import run_batch, write_outputs

from .conftest import has_tesseract


def test_vendor_b_layout(sample_dir, templates):
    inv = process_file(sample_dir / "B_E001-312.pdf", templates)
    assert inv.vendor == "Distribuidora Andina EIRL"
    assert inv.invoice_no == "E001-312" and inv.date.month in (11, 12)
    assert all(it.code for it in inv.items)              # vendor-specific column captured
    assert inv.status == "OK"


def test_unknown_vendor_is_reported(sample_dir, templates):
    inv = process_file(sample_dir / "X_unknown_vendor.pdf", templates)
    assert inv.status == "ERROR" and "No template" in inv.errors[0]


@has_tesseract
def test_scanned_invoice_via_ocr(sample_dir, templates):
    inv = process_file(sample_dir / "A_F001-1007_scanned.pdf", templates)
    assert inv.ocr is True
    assert inv.invoice_no == "F001-1007"                  # O->0 OCR correction applied
    assert len(inv.items) >= 2 and inv.status == "OK"    # math checks pass on OCR output


@has_tesseract
def test_full_batch_parallel(sample_dir, templates, tmp_path):
    files = sorted(sample_dir.glob("*.pdf"))
    invoices = run_batch(files, templates, workers=2)
    counts = Counter(i.status for i in invoices)
    assert counts == {"OK": 9, "REVIEW": 3, "ERROR": 1}
    dups = [i for i in invoices if "Duplicate invoice number in batch" in i.warnings]
    assert len(dups) == 2
    paths = write_outputs(invoices, tmp_path)
    import openpyxl
    wb = openpyxl.load_workbook(paths["excel"])
    assert wb.sheetnames == ["Invoices", "Line Items", "Issues", "By Client"]
    assert wb["Invoices"].max_row == len(files) + 1
