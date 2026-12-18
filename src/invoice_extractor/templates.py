"""Vendor templates: one YAML file per invoice layout, no code changes to add a vendor."""
from __future__ import annotations

import re
from functools import cached_property
from pathlib import Path

import yaml
from pydantic import BaseModel


class Template(BaseModel):
    vendor: str
    match: str
    tax_rate: float = 0.18
    fields: dict[str, str]
    totals: dict[str, str]
    line_regex: str

    @cached_property
    def line_re(self) -> re.Pattern:
        return re.compile(self.line_regex, re.MULTILINE)

    def matches(self, text: str) -> bool:
        return re.search(self.match, text, re.IGNORECASE) is not None

    def field(self, name: str, text: str) -> str | None:
        pattern = self.fields.get(name)
        m = re.search(pattern, text) if pattern else None
        return m.group(1).strip() if m else None

    def total(self, name: str, text: str) -> float | None:
        m = re.search(self.totals[name], text) if name in self.totals else None
        return float(m.group(1).replace(",", "")) if m else None


def load_templates(folder: str | Path) -> list[Template]:
    templates = [Template(**yaml.safe_load(p.read_text(encoding="utf-8")))
                 for p in sorted(Path(folder).glob("*.y*ml"))]
    if not templates:
        raise FileNotFoundError(f"No templates found in {folder}")
    return templates


def pick_template(text: str, templates: list[Template]) -> Template | None:
    return next((t for t in templates if t.matches(text)), None)
