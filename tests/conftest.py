import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def sample_dir():
    """Regenerate the demo batch once per test session (deterministic seed)."""
    subprocess.run([sys.executable, str(ROOT / "examples" / "make_sample_invoices.py")], check=True, capture_output=True)
    return ROOT / "examples" / "invoices"


@pytest.fixture(scope="session")
def templates():
    from invoice_extractor.templates import load_templates
    return load_templates(ROOT / "templates")


has_tesseract = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract not installed")
