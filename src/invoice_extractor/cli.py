"""invoice-extract examples/invoices -t templates -o output --workers 4"""
from __future__ import annotations

import argparse
import logging
import time
from collections import Counter
from pathlib import Path

from .pipeline import run_batch, write_outputs
from .templates import load_templates


def main(argv=None):
    ap = argparse.ArgumentParser(description="Extract invoice PDFs (text or scanned) into a validated Excel")
    ap.add_argument("folder", type=Path)
    ap.add_argument("-t", "--templates", type=Path, default=Path("templates"))
    ap.add_argument("-o", "--out", type=Path, default=Path("output"))
    ap.add_argument("-w", "--workers", type=int, default=4)
    ap.add_argument("--ocr-lang", default="eng+spa", help="tesseract languages for scanned PDFs")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    files = sorted(args.folder.rglob("*.pdf"))
    t0 = time.perf_counter()
    invoices = run_batch(files, load_templates(args.templates), args.workers, args.ocr_lang)
    paths = write_outputs(invoices, args.out)

    for inv in invoices:
        flag = " (OCR)" if inv.ocr else ""
        print(f"{inv.status:7} {inv.source_file:28} {inv.vendor or '-':28} total={inv.total}{flag}")
    counts = Counter(i.status for i in invoices)
    print(f"\n{len(files)} files in {time.perf_counter() - t0:.1f}s · OK {counts['OK']} · "
          f"REVIEW {counts['REVIEW']} · ERROR {counts['ERROR']}")
    print(f"Excel: {paths['excel']}   JSON: {paths['json']}")


if __name__ == "__main__":
    main()
