"""Invoice data model with business-rule validation."""
from __future__ import annotations

import datetime as dt
import re

from pydantic import BaseModel, Field

TOL = 0.02  # rounding tolerance


class LineItem(BaseModel):
    description: str
    code: str | None = None
    qty: float
    unit_price: float
    amount: float


class Invoice(BaseModel):
    source_file: str
    vendor: str | None
    ocr: bool = False
    invoice_no: str | None = None
    date: dt.date | None = None
    client: str | None = None
    client_ruc: str | None = None
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    tax_rate: float = 0.18
    items: list[LineItem] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @property
    def status(self) -> str:
        return "ERROR" if self.errors else "REVIEW" if self.warnings else "OK"

    def validate_amounts(self) -> None:
        """Business checks an accountant would do by hand."""
        for name in ("invoice_no", "date", "client", "total"):
            if getattr(self, name) in (None, ""):
                self.errors.append(f"Missing field: {name}")
        if not self.items:
            self.errors.append("No line items found")
        if self.client_ruc and not re.fullmatch(r"(10|15|17|20)\d{9}", self.client_ruc):
            self.warnings.append(f"Unusual RUC format: {self.client_ruc}")
        for i, it in enumerate(self.items, 1):
            if abs(it.qty * it.unit_price - it.amount) > TOL:
                self.warnings.append(f"Line {i}: qty × price = {it.qty * it.unit_price:.2f} ≠ {it.amount:.2f}")
        lines_sum = round(sum(it.amount for it in self.items), 2)
        if self.subtotal is not None and abs(lines_sum - self.subtotal) > TOL:
            self.warnings.append(f"Sum of lines {lines_sum:.2f} ≠ subtotal {self.subtotal:.2f}")
        if self.subtotal is not None and self.tax is not None and abs(self.subtotal * self.tax_rate - self.tax) > TOL + 0.01:
            self.warnings.append(f"Tax {self.tax:.2f} ≠ {self.tax_rate:.0%} of subtotal")
        if None not in (self.subtotal, self.tax, self.total) and abs(self.subtotal + self.tax - self.total) > TOL:
            self.warnings.append(f"Subtotal + tax ≠ total {self.total:.2f}")
