"""The command: arguments, exit codes, and the M1 docket (no model calls)."""
import datetime
import subprocess
import sys

import pytest

from conftest import scanned_page
from md_visit_docket import __version__, cli

NOW = datetime.datetime(2026, 11, 5, 11, 40)


def _run(*argv):
    return cli.main([str(a) for a in argv], now=NOW)


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"md-visit-docket {__version__}"


def test_help_flag(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--help"])
    assert stop.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: md-visit-docket")
    for flag in ("--output", "--visit-date", "--endpoint", "--model", "--force"):
        assert flag in out


def test_output_is_required(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["some.pdf"])
    assert stop.value.code == 2


def test_installed_command_runs():
    result = subprocess.run(
        [sys.executable, "-m", "md_visit_docket.cli", "--version"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"md-visit-docket {__version__}"


def test_writes_a_docket_of_the_folder(make_pdf, tmp_path, capsys):
    folder = tmp_path / "visit"
    make_pdf("10-labs.pdf", folder=folder)
    make_pdf("2-scan.pdf", scanned_page(), folder=folder)
    out = tmp_path / "docket.md"
    assert _run(folder, "-o", out, "--visit-date", "2026-11-12") == 0
    text = out.read_text()
    assert text.startswith("# Visit docket — 2026-11-12\n")
    assert text.index("2-scan.pdf") < text.index("10-labs.pdf")
    assert "| 1 | 2-scan.pdf |" in text and "| 2 | 10-labs.pdf |" in text
    assert "Not transcribed: no text layer (scanned)" in text
    assert "Not transcribed: model not called (M1)" in text
    assert "Generated 2026-11-05 11:40 (local time)" in text
    assert "Docket written" in capsys.readouterr().out


def test_inputs_are_unchanged(make_pdf, tmp_path):
    paths = [make_pdf("a.pdf"), make_pdf("b.pdf", scanned_page())]
    before = [p.read_bytes() for p in paths]
    assert _run(*paths, "-o", tmp_path / "docket.md") == 0
    assert [p.read_bytes() for p in paths] == before


def test_output_must_be_markdown(make_pdf, tmp_path, capsys):
    assert _run(make_pdf("a.pdf"), "-o", tmp_path / "docket.txt") == 2
    assert "must be a .md file" in capsys.readouterr().err
    assert not (tmp_path / "docket.txt").exists()


def test_bad_visit_date(make_pdf, tmp_path, capsys):
    assert _run(make_pdf("a.pdf"), "-o", tmp_path / "d.md",
                "--visit-date", "12/11/2026") == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_existing_docket_needs_force(make_pdf, tmp_path, capsys):
    pdf = make_pdf("a.pdf")
    out = tmp_path / "docket.md"
    out.write_text("keep me\n")
    assert _run(pdf, "-o", out) == 2
    assert "already exists" in capsys.readouterr().err
    assert out.read_text() == "keep me\n"
    assert _run(pdf, "-o", out, "--force") == 0
    assert out.read_text().startswith("# Visit docket")


def test_docket_cannot_be_an_input(tmp_path, capsys):
    trap = tmp_path / "notes.md"
    trap.write_text("x")
    assert _run(trap, "-o", trap, "--force") == 2
    assert "cannot be one of the inputs" in capsys.readouterr().err
    assert trap.read_text() == "x"


def test_bad_inputs_exit_1_and_write_nothing(make_pdf, tmp_path, capsys):
    fake = tmp_path / "fake.pdf"
    fake.write_text("plain text")
    out = tmp_path / "docket.md"
    assert _run(make_pdf("good.pdf"), fake, tmp_path / "gone.pdf", "-o", out) == 1
    err = capsys.readouterr().err
    assert "fake.pdf: not a PDF" in err and "gone.pdf: not found" in err
    assert not out.exists()


def test_empty_folder_exits_1(tmp_path, capsys):
    folder = tmp_path / "empty"
    folder.mkdir()
    assert _run(folder, "-o", tmp_path / "docket.md") == 1
    assert "no PDF files" in capsys.readouterr().err


def test_same_file_twice_exits_1(make_pdf, tmp_path):
    pdf = make_pdf("a.pdf")
    assert _run(pdf, pdf, "-o", tmp_path / "docket.md") == 1
