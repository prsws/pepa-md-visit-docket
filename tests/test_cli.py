"""M0: the command exists, answers --version and --help, and does nothing else yet."""
import subprocess
import sys

import pytest

from md_visit_docket import __version__, cli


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


def test_m0_does_nothing_yet(capsys, tmp_path):
    out = tmp_path / "docket.md"
    assert cli.main([str(tmp_path), "-o", str(out)]) == 2
    assert "not built yet" in capsys.readouterr().err
    assert not out.exists()


def test_installed_command_runs():
    result = subprocess.run(
        [sys.executable, "-m", "md_visit_docket.cli", "--version"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"md-visit-docket {__version__}"
