"""The command: arguments, exit codes, and the docket. The model is the fake
one from conftest.py and host names are resolved by a stand-in."""
import datetime
import subprocess
import sys

import pytest

from conftest import (
    CLASSIFY_LAB,
    FakeModel,
    lab_page,
    local_resolver,
    scan_with_text,
    scanned_page,
)
from md_visit_docket import __version__, cli

NOW = datetime.datetime(2026, 11, 5, 11, 40)
ENV = {"PEPA_DOCKET_MODEL": "test-model"}


def _run(*argv, fake=None, environ=ENV, resolve=local_resolver):
    fake = fake or FakeModel()
    return cli.main([str(a) for a in argv], now=NOW, http=fake.client(),
                    resolve=resolve, environ=environ)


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


def test_writes_a_docket_of_the_folder(make_pdf, fake_model, tmp_path, capsys):
    folder = tmp_path / "visit"
    make_pdf("10-labs.pdf", folder=folder)
    make_pdf("2-scan.pdf", scanned_page(), folder=folder)
    out = tmp_path / "docket.md"
    fake = fake_model()
    assert _run(folder, "-o", out, "--visit-date", "2026-11-12", fake=fake) == 4
    text = out.read_text()
    assert text.startswith("# Visit docket \u2014 2026-11-12\n")
    assert ("| 1 | 2-scan.pdf | (not printed) | (not printed) | (not printed) "
            "| 1 | Not transcribed: no text layer (scanned) |") in text
    assert ("| 2 | 10-labs.pdf | PERSONA DE PRUEBA | (not printed) "
            "| LABORATORIO CLINICO DE PRUEBA | 1 | Transcribed |") in text
    assert "## Results \u2014 10-labs.pdf\n" in text
    assert "## Results \u2014 2-scan.pdf" not in text
    assert "| Glucosa | 104 | mg/dL | 70-99 | H | 1 |" in text
    assert ("Tool v0.1.0 \u00b7 Model: fake-model-1 \u00b7 Prompts: "
            "classify-v2, lab-page-v2 \u00b7 Generated 2026-11-05 11:40 "
            "(local time)") in text
    assert "## Rejected\nNone." in text
    assert len(fake.chat_bodies) == 2
    assert "Docket written" in capsys.readouterr().out


def test_only_scans_means_no_model_traffic(make_pdf, fake_model, tmp_path):
    fake = fake_model()
    out = tmp_path / "docket.md"
    assert _run(make_pdf("scan.pdf", scanned_page()), "-o", out, fake=fake) == 4
    assert fake.requests == []
    assert "Model: (not called) \u00b7 Prompts: (none)" in out.read_text()


def test_scans_are_listed_one_per_line(make_pdf, tmp_path, capsys):
    bare = make_pdf("2.pdf", scanned_page())
    hidden = make_pdf("3 with space.pdf", scan_with_text(["INVENTED HIDDEN TEXT"] * 5))
    assert _run(make_pdf("1.pdf"), bare, hidden, "-o", tmp_path / "d.md") == 4
    shown = capsys.readouterr().out.splitlines()
    assert shown[0].startswith("Docket written")
    assert shown[1:] == [f"Scan: {bare}", f"Scan: {hidden}"]


def test_no_scans_means_exit_0_and_no_list(make_pdf, tmp_path, capsys):
    assert _run(make_pdf("1.pdf"), "-o", tmp_path / "d.md") == 0
    assert "Scan:" not in capsys.readouterr().out


def test_hidden_text_is_not_read_or_sent(make_pdf, fake_model, tmp_path):
    lines = ["Glucosa      104   mg/dL   70-99   INVENTED"] * 5
    fake, out = fake_model(), tmp_path / "d.md"
    assert _run(make_pdf("s.pdf", lab_page(), scan_with_text(lines)), "-o", out, fake=fake) == 4
    text = out.read_text()
    shown = text.split("| File | SHA-256 |")[0]  # a fingerprint can hold any digits by chance
    assert fake.requests == [] and "104" not in shown and "## Results" not in shown
    assert ("| (not read) | (not read) | (not read) | 2 | Not transcribed: scanned; "
            "the text behind the picture cannot be trusted |") in text


def test_a_failed_run_does_not_return_4(make_pdf, fake_model, tmp_path, capsys):
    out = tmp_path / "d.md"
    assert _run(make_pdf("1.pdf"), make_pdf("2.pdf", scanned_page()), "-o", out,
                fake=fake_model(down=True)) == 3
    assert not out.exists() and "Scan:" not in capsys.readouterr().out


def test_rejected_field_reaches_the_docket(make_pdf, fake_model, tmp_path):
    fake = fake_model(replies=[dict(CLASSIFY_LAB, patient_name="JOSE REYES")])
    out = tmp_path / "docket.md"
    assert _run(make_pdf("labs.pdf"), "-o", out, fake=fake) == 0
    text = out.read_text()
    assert ('| labs.pdf | 1 | Patient name "JOSE REYES" '
            '| not found on page 1 |') in text
    assert "JOSE REYES |" not in text.split("## Rejected")[0]


def test_inputs_are_unchanged(make_pdf, tmp_path):
    paths = [make_pdf("a.pdf"), make_pdf("b.pdf", scanned_page())]
    before = [p.read_bytes() for p in paths]
    assert _run(*paths, "-o", tmp_path / "docket.md") == 4
    assert [p.read_bytes() for p in paths] == before


def test_no_model_name_exits_2(make_pdf, fake_model, tmp_path, capsys):
    fake = fake_model()
    assert _run(make_pdf("a.pdf"), "-o", tmp_path / "d.md", fake=fake,
                environ={}) == 2
    assert "no model name" in capsys.readouterr().err
    assert fake.requests == []


def test_model_flag_and_endpoint_variable(make_pdf, fake_model, tmp_path):
    fake = fake_model()
    asked = []

    def resolve(host, port):
        asked.append((host, port))
        return local_resolver(host, port)
    env = {"PEPA_DOCKET_ENDPOINT": "http://studio.lan:7999/v1"}
    assert _run(make_pdf("a.pdf"), "-o", tmp_path / "d.md", "--model",
                "test-model", fake=fake, environ=env, resolve=resolve) == 0
    assert asked == [("studio.lan", 7999)]
    assert str(fake.requests[0].url) == "http://studio.lan:7999/v1/models"


def test_public_endpoint_exits_2_before_any_connection(make_pdf, fake_model,
                                                        tmp_path, capsys):
    fake = fake_model()

    def public(host, port):
        return [(2, 1, 6, "", ("93.184.215.14", port))]
    out = tmp_path / "d.md"
    assert _run(make_pdf("a.pdf"), "-o", out, "--endpoint",
                "https://api.example.com/v1", fake=fake, resolve=public) == 2
    assert "not on the local network" in capsys.readouterr().err
    assert fake.requests == []
    assert not out.exists()


def test_endpoint_down_exits_3_and_writes_nothing(make_pdf, fake_model,
                                                  tmp_path, capsys):
    out = tmp_path / "d.md"
    assert _run(make_pdf("a.pdf"), "-o", out, fake=fake_model(down=True)) == 3
    assert "no docket was written" in capsys.readouterr().err
    assert not out.exists()


def test_model_not_served_exits_2(make_pdf, fake_model, tmp_path, capsys):
    out = tmp_path / "d.md"
    assert _run(make_pdf("a.pdf"), "-o", out,
                fake=fake_model(models=["something-else"])) == 2
    assert "is not served" in capsys.readouterr().err
    assert not out.exists()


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
