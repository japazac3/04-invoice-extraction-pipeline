"""Batch processing (parallel) + Excel/JSON output."""
from __future__ import annotations

import json
import logging
import multiprocessing
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import partial
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

from .extract import process_file
from .models import Invoice
from .templates import Template

log = logging.getLogger(__name__)
FILLS = {"OK": "C6EFCE", "REVIEW": "FFEB9C", "ERROR": "FFC7CE"}


def run_batch(files: list[Path], templates: list[Template], workers: int = 4, ocr_lang: str = "eng+spa") -> list[Invoice]:
    job = partial(process_file, templates=templates, ocr_lang=ocr_lang)
    results: list[Invoice] = []
    if workers <= 1:
        results = [job(f) for f in files]
    else:
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = {pool.submit(job, f): f for f in files}
            for fut in as_completed(futures):
                try:
                    results.append(fut.result())
                except Exception as exc:  # corrupt PDF etc. -> reported, batch continues
                    results.append(Invoice(source_file=futures[fut].name, vendor=None, errors=[f"Crash: {exc!r}"]))
    # cross-document check: the same invoice number must not appear twice
    counts = Counter((i.vendor, i.invoice_no) for i in results if i.invoice_no)
    for inv in results:
        if inv.invoice_no and counts[(inv.vendor, inv.invoice_no)] > 1:
            inv.warnings.append("Duplicate invoice number in batch")
    return sorted(results, key=lambda i: i.source_file)


def _style(ws, name: str, status_col: str | None = None) -> None:
    if ws.max_row > 1:
        t = Table(displayName=name, ref=ws.dimensions)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=False)
        ws.add_table(t)
    ws.freeze_panes = "A2"
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 3, 70)
        if col[0].value == "date":
            ws.column_dimensions[col[0].column_letter].width = 12
            for c in col[1:]:
                c.number_format = "yyyy-mm-dd"
    if status_col:
        idx = [c.value for c in ws[1]].index(status_col)
        for row in ws.iter_rows(min_row=2):
            fill = FILLS.get(row[idx].value)
            if fill:
                row[idx].fill = PatternFill("solid", fgColor=fill)
                row[idx].font = Font(bold=True)


def write_outputs(invoices: list[Invoice], out: Path) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    head = pd.DataFrame([{
        "file": i.source_file, "status": i.status, "vendor": i.vendor, "invoice_no": i.invoice_no,
        "date": i.date, "client": i.client, "client_ruc": i.client_ruc, "lines": len(i.items),
        "subtotal": i.subtotal, "tax": i.tax, "total": i.total, "ocr": "yes" if i.ocr else "",
        "notes": "; ".join(i.errors + i.warnings)} for i in invoices])
    lines = pd.DataFrame([{"file": i.source_file, "invoice_no": i.invoice_no, "vendor": i.vendor,
                           **it.model_dump()} for i in invoices for it in i.items])
    issues = pd.DataFrame([{"file": i.source_file, "invoice_no": i.invoice_no, "severity": sev, "issue": msg}
                           for i in invoices for sev, msgs in (("ERROR", i.errors), ("REVIEW", i.warnings))
                           for msg in msgs], columns=["file", "invoice_no", "severity", "issue"])
    ok = head[head["status"] != "ERROR"]
    summary = (ok.groupby(["vendor", "client"], dropna=False)
                 .agg(invoices=("file", "count"), subtotal=("subtotal", "sum"), tax=("tax", "sum"), total=("total", "sum"))
                 .round(2).reset_index()) if len(ok) else pd.DataFrame()

    xlsx = out / "invoices.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as xw:
        for name, df, status in [("Invoices", head, "status"), ("Line Items", lines, None),
                                 ("Issues", issues, "severity"), ("By Client", summary, None)]:
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            _style(ws, name.replace(" ", ""), status)
            money = {"subtotal", "tax", "total", "unit_price", "amount"}
            for c in ws[1]:
                if c.value in money:
                    for cell in ws[c.column_letter][1:]:
                        cell.number_format = '#,##0.00'
    js = out / "invoices.json"
    js.write_text(json.dumps([i.model_dump(mode="json") | {"status": i.status} for i in invoices],
                             ensure_ascii=False, indent=2), encoding="utf-8")
    return {"excel": xlsx, "json": js}
