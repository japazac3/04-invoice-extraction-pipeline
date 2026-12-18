# Invoice Extraction Pipeline: PDF and Scanned Invoices to a Validated Excel

![CI](https://github.com/japazac3/04-invoice-extraction-pipeline/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

Processes a folder of invoices from **multiple vendors with different layouts**, including **scanned (image-only) PDFs**. It extracts header fields and line items, **checks the accounting**, and delivers an Excel file where every invoice is marked **OK / REVIEW / ERROR** with the reason.

![Invoices sheet](docs/invoices_sheet.png)

## Pipeline
```
PDF ──► text layer? ──yes──► pdfplumber text
            │no
            └──► render 300 dpi ─► OpenCV cleanup (binarize, erase table grid) ─► Tesseract OCR ─► O→0 fixes
                                                   │
         vendor template (YAML) ◄── auto-detected ─┘
                │
     fields + line items (regex) ─► pydantic model ─► accounting checks ─► Excel + JSON
```

## Features
| | |
|---|---|
| **Template per vendor** | Each layout is a small YAML file (`templates/`): labels, date format, column order, totals. Adding a vendor means adding a file, with **no code changes**. |
| **OCR fallback** | Pages without a text layer are OCR'd automatically. OpenCV first removes table grid lines, which otherwise make Tesseract skip entire rows. |
| **Accounting validation** | Required fields present · qty × unit price = amount · Σ lines = subtotal · tax = 18% of subtotal · subtotal + tax = total · RUC format · **duplicate invoice numbers across the batch** |
| **Parallel** | `ProcessPoolExecutor` (spawn-safe). One corrupt file never stops the batch. |
| **Output** | `invoices.xlsx` with Invoices (color-coded status and notes), Line Items, Issues and By Client sheets, plus `invoices.json` for APIs and databases |

## Demo batch (`examples/`)
`make_sample_invoices.py` builds 13 fictional PDFs that reproduce real-world problems:
2 vendor layouts · 1 scanned invoice · 1 typo in the total · 1 duplicated invoice · 1 unknown vendor.

```
9 OK · 3 REVIEW (wrong total, duplicate ×2) · 1 ERROR (unknown vendor)
```

## Run it
```bash
# system dependency for scanned PDFs: Tesseract (apt install tesseract-ocr / winget install UB-Mannheim.TesseractOCR)
pip install -e ".[dev]"
python examples/make_sample_invoices.py
invoice-extract examples/invoices -t templates -o output --workers 4
pytest -v
```
Docker (Tesseract included):
```bash
docker build -t invoice-extractor .
docker run --rm -v "$PWD/examples/invoices:/data" -v "$PWD/output:/app/output" invoice-extractor /data
```

## Tests
- Validation rules: OK, wrong total, line math, RUC format, missing fields, OCR digit correction
- Vendor B layout parsing (different labels, date format and extra code column)
- **A scanned invoice is read via OCR and passes every accounting check**
- The full parallel batch produces exactly 9 OK / 3 REVIEW / 1 ERROR, plus the Excel structure

## Tech
Python · pdfplumber · Tesseract · OpenCV · pydantic · pandas · openpyxl · multiprocessing · pytest · Docker
