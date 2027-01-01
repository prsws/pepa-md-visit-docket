"""Faults fixed before the web GUI: the proxy, a missing output folder, files
with the same name, "(not read)" and the word "Origin". Invented files only."""
import httpx
import pytest

from aiic_pages import KNEE, SCAN, aiic_page
from caparra_pages import caparra_page
from conftest import CLASSIFY_LAB, FakeModel, lab_page, scanned_page
from md_visit_docket.endpoint import ModelClient
from test_cli import _run
from test_lab_plaza_caparra import GOOD, docket

PROXIES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def _proxies(client):
    """The ways out that a client would use in place of a direct connection."""
    return [way for way in client._mounts.values() if way is not None]


def test_the_model_client_uses_no_proxy(monkeypatch):
    for name in PROXIES:
        monkeypatch.setenv(name, "http://proxy.example.com:3128")
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    with httpx.Client() as ordinary:
        assert _proxies(ordinary)  # the settings above do reach a client that looks at them
    with ModelClient("http://192.168.10.5:7999/v1", "test-model").http as own:
        assert not _proxies(own) and own.trust_env is False
        assert own.timeout == httpx.Timeout(600.0, connect=10.0)


@pytest.mark.parametrize("make_it", [lambda path: None, lambda path: path.write_text("a file")])
def test_a_missing_output_folder_stops_before_any_reading(make_pdf, tmp_path, capsys, monkeypatch, make_it):
    monkeypatch.setattr("md_visit_docket.pdftext.read_pdf", lambda path: pytest.fail("a PDF was read"))
    folder, fake = tmp_path / "nowhere", FakeModel()
    make_it(folder)
    assert _run(make_pdf("1.pdf"), "-o", folder / "d.md", fake=fake) == 2
    shown = capsys.readouterr()
    assert shown.err == f"md-visit-docket: {folder}: there is no such folder to write the docket in\n"
    assert shown.out == "" and fake.requests == []


def test_an_output_with_no_folder_goes_where_the_command_runs(make_pdf, tmp_path, monkeypatch):
    path = make_pdf("1.pdf")
    monkeypatch.chdir(tmp_path)
    assert _run(path, "-o", "d.md") == 0 and (tmp_path / "d.md").exists()


def _headings(text):
    return [line for line in text.splitlines() if line.startswith(("## Results", "## Reading"))]


def _table(text, top):
    """The first cell of each row of the table under this heading row."""
    rows = text.split(top + "\n", 1)[1].split("\n\n")[0].splitlines()[1:]
    return [row.split(" | ")[0].removeprefix("| ") for row in rows]


REJECTED, PRINTS = "| File | Page | What | Reason |", "| File | SHA-256 |"


def test_results_of_two_files_with_one_name_are_told_apart(make_pdf, tmp_path):
    paths = [make_pdf("labs.pdf", lab_page(), folder=tmp_path / "a"),
             make_pdf("other.pdf", lab_page(rows=[("Sodio", "141", "mmol/L", "136-145", "")])),
             make_pdf("labs.pdf", lab_page(rows=[("Glucosa", "88", "mg/dL", "70-99", "")]), folder=tmp_path / "b")]
    fake = FakeModel(default=dict(CLASSIFY_LAB, patient_name="NADIE INVENTADO"))
    out = tmp_path / "d.md"
    assert _run(*paths, "-o", out, fake=fake) == 0
    text = out.read_text()
    assert _headings(text) == ["## Results \u2014 labs.pdf (document 1)", "## Results \u2014 other.pdf",
                               "## Results \u2014 labs.pdf (document 3)"]
    rejected = _table(text, REJECTED)
    assert set(rejected) == {"labs.pdf (document 1)", "other.pdf", "labs.pdf (document 3)"}
    assert _table(text, PRINTS) == ["labs.pdf (document 1)", "other.pdf", "labs.pdf (document 3)"]
    assert "| 1 | labs.pdf | " in text and "| 3 | labs.pdf | " in text  # this table has the number already


def test_readings_of_two_files_with_one_name_are_told_apart(make_pdf, tmp_path):
    paths = [make_pdf("x.pdf", aiic_page([*body[:-1], "*ADDENDUM:*", "Added.", body[-1]]), folder=tmp_path / folder)
             for folder, body in (("a", KNEE), ("b", SCAN[:-1] + [SCAN[-1].removeprefix("+")]))]
    _, text, _ = docket(tmp_path, *paths)
    assert _headings(text) == ["## Reading \u2014 x.pdf (document 1)", "## Reading \u2014 x.pdf (document 2)"]
    assert set(_table(text, REJECTED)) == {"x.pdf (document 1)", "x.pdf (document 2)"}


def test_a_name_that_only_looks_the_same_is_numbered(make_pdf, tmp_path):
    """One accent can be stored in two ways, and both look alike."""
    paths = [make_pdf(name, caparra_page([GOOD]), folder=tmp_path / folder)
             for folder, name in (("a", "an\u00e1lisis.pdf"), ("b", "ana\u0301lisis.pdf"))]
    _, text, _ = docket(tmp_path, *paths)
    assert [h.rsplit(" (", 1)[1] for h in _headings(text)] == ["document 1)", "document 2)"]


def test_names_that_differ_get_no_number(make_pdf, tmp_path):
    _, text, _ = docket(tmp_path, make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf", aiic_page(KNEE)))
    assert _headings(text) == ["## Results \u2014 1.pdf", "## Reading \u2014 2.pdf"]
    assert _table(text, PRINTS) == ["1.pdf", "2.pdf"]


def test_the_provider_is_called_origin(make_pdf, tmp_path):
    fake, out = FakeModel(default=dict(CLASSIFY_LAB, source_name="LAB INVENTADO")), tmp_path / "d.md"
    assert _run(make_pdf("1.pdf"), "-o", out, fake=fake) == 0
    text = out.read_text()
    assert "| Service date (as printed) | Origin (as printed) | Pages |" in text and "Source" not in text
    assert '| 1.pdf | 1 | Origin "LAB INVENTADO" | not found on page 1 |' in text


def test_what_nobody_looked_for_is_not_read(make_pdf, tmp_path):
    """"(not printed)" says something about the page. Here nothing is known of it."""
    fake, out = FakeModel(replies=["nonsense", "nonsense"]), tmp_path / "d.md"
    assert _run(make_pdf("1.pdf"), make_pdf("2.pdf", scanned_page()), "-o", out, fake=fake) == 4
    text = out.read_text()
    nothing = "(not read) | (not read) | (not read) | 1"
    assert f"| 1 | 1.pdf | {nothing} | Not transcribed: model output invalid |" in text
    assert f"| 2 | 2.pdf | {nothing} | Not transcribed: no text layer (scanned) |" in text
    assert "(not printed)" not in text


def test_what_was_looked_for_and_is_not_there_is_still_not_printed(make_pdf, tmp_path):
    fake = FakeModel(default={"doc_type": "other", "patient_name": None, "service_date": None, "source_name": None})
    out = tmp_path / "d.md"
    assert _run(make_pdf("1.pdf"), "-o", out, fake=fake) == 0
    assert "| 1 | 1.pdf | (not printed) | (not printed) | (not printed) | 1 |" in out.read_text()
