"""Live check against the real model endpoint (spec section 13, M4).

Skipped unless run on purpose:
    PEPA_DOCKET_MODEL=qwen3.8-27b-4bit .venv/bin/python -m pytest -m live -s
It uses only a synthetic PDF made here, and the endpoint guard still applies.
"""
import os

import pytest

from conftest import lab_page, scanned_page
from md_visit_docket import cli

pytestmark = pytest.mark.live


def test_live_synthetic_lab_report(make_pdf, tmp_path):
    if not os.environ.get("PEPA_DOCKET_MODEL"):
        pytest.skip("set PEPA_DOCKET_MODEL to a model the endpoint serves")
    labs = make_pdf("01-labs.pdf", lab_page())
    scan = make_pdf("02-scan.pdf", scanned_page())
    out = tmp_path / "docket.md"
    assert cli.main([str(labs), str(scan), "-o", str(out),
                     "--visit-date", "2026-11-12"]) == 4  # one is a scan
    text = out.read_text()
    print("\n" + text)
    assert "| 1 | 01-labs.pdf |" in text and "| Transcribed |" in text
    assert "Not transcribed: no text layer (scanned)" in text
    assert "| Glucosa | 104 |" in text
