"""One bad or unknown file must not cost the others. Invented files only."""
import pytest

from caparra_pages import caparra_page
from conftest import FakeModel, lab_page, scanned_page
from md_visit_docket import templates
from md_visit_docket.collect import InputError, collect_inputs
from md_visit_docket.pdftext import read_all
from test_lab_plaza_caparra import GOOD, MODEL, docket


@pytest.fixture
def good(make_pdf):
    return make_pdf("good.pdf", caparra_page([GOOD]))


def broken(tmp_path, name="bad.pdf", data=b"%PDF-1.4 broken"):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def test_a_damaged_file_is_listed_and_the_rest_is_kept(good, tmp_path, capsys):
    bad = broken(tmp_path)
    code, text, _ = docket(tmp_path, bad, good)
    assert code == 5 and "| HEMOGLOBIN | 14.10 |" in text
    assert ("| 1 | bad.pdf | (not read) | (not read) | (not read) | (not read) "
            "| Not transcribed: could not be opened (not a PDF, or damaged) |") in text
    assert ("**This docket is not finished: 1 document was not read.**\n\n"
            "- Document 1, bad.pdf: could not be opened (not a PDF, or damaged)\n\n## Documents") in text
    shown = capsys.readouterr()
    assert shown.out.splitlines()[1:] == [f"Not read: {bad}"] and shown.err == ""


def test_locked_and_empty_files_are_listed(good, make_encrypted_pdf, make_empty_pdf, tmp_path):
    locked = make_encrypted_pdf("locked.pdf", user_password="secret", owner_password="owner")
    code, text, _ = docket(tmp_path, good, locked, make_empty_pdf("empty.pdf"))
    assert code == 5 and "2 documents were not read" in text
    assert "could not be opened (password-protected)" in text and "could not be opened (has no pages)" in text


@pytest.mark.parametrize("now, reason", [(b"/Typf /Page", "damaged: not all of its pages can be read"),
                                         (b"/Type /Pagf", "text could not be read")])
def test_a_file_that_lost_a_page_is_listed(good, make_pdf, tmp_path, now, reason):
    was = b"/Type /Page"
    data = make_pdf("whole.pdf", caparra_page([GOOD]), caparra_page([GOOD.replace("14.10", "13.20")])).read_bytes()
    last = data.rindex(was + b" ") if was + b" " in data else data.rindex(was + b"\n")
    bad = broken(tmp_path, data=data[:last] + now + data[last + len(was):])
    code, text, _ = docket(tmp_path, good, bad)
    assert code == 5 and text.count("| HEMOGLOBIN |") == 1
    assert f"- Document 2, bad.pdf: could not be opened ({reason})" in text


def test_two_damaged_files_are_not_called_the_same(good, tmp_path):
    _, text, _ = docket(tmp_path, good, broken(tmp_path, "a.pdf"), broken(tmp_path, "b.pdf"))
    assert text.count("| Not transcribed: could not be opened") == 2 and "the same file" not in text


def test_a_damaged_file_with_a_scan_gives_5_and_lists_both(good, make_pdf, tmp_path, capsys):
    scan, bad = make_pdf("scan.pdf", scanned_page()), broken(tmp_path)
    assert docket(tmp_path, good, scan, bad)[0] == 5
    assert capsys.readouterr().out.splitlines()[1:] == [f"Scan: {scan}", f"Not read: {bad}"]


def test_nothing_readable_still_stops(tmp_path):
    code, text, _ = docket(tmp_path, broken(tmp_path))
    assert (code, text) == (1, "")


def test_a_file_that_is_not_there_still_stops(good, tmp_path):
    bad = broken(tmp_path)
    with pytest.raises(InputError) as stop:
        read_all([good, bad, tmp_path / "gone.pdf"])
    assert "gone.pdf: not found" in str(stop.value) and "bad.pdf: not a PDF" in str(stop.value)


def test_a_fault_in_a_template_does_not_stop_the_others(good, make_pdf, tmp_path, monkeypatch):
    real = templates.TEMPLATES

    class Faulty:
        @staticmethod
        def read(path):
            if path.name == "odd.pdf":
                raise ValueError("private text")
            return real[0].read(path)
    monkeypatch.setattr(templates, "TEMPLATES", [Faulty])
    code, text, _ = docket(tmp_path, good, make_pdf("odd.pdf", caparra_page([GOOD, GOOD])))
    assert code == 5 and "a template stopped with an error (ValueError)" in text and "private text" not in text


# ---------------------------------------------------------------- the model

@pytest.mark.parametrize("fake, why", [
    (FakeModel(down=True), "it could not be reached"), (FakeModel(models=["another"]), "the one named is not served")])
def test_a_model_that_is_not_available(good, make_pdf, tmp_path, capsys, fake, why):
    other = make_pdf("other.pdf", lab_page())
    code, text, _ = docket(tmp_path, good, other, fake=fake, environ=MODEL)
    assert code == 5 and "| HEMOGLOBIN | 14.10 |" in text
    assert f"- Document 2, other.pdf: needs the model, and {why}" in text
    assert f"Needs the model: {other}" in capsys.readouterr().out


def test_a_model_that_stops_halfway(make_pdf, tmp_path):
    class Tired(FakeModel):
        def handler(self, request):
            self.down = len(self.requests) >= 3  # the list, and two answers for the first file
            return super().handler(request)
    fake = Tired()
    files = [make_pdf("1.pdf", lab_page()), make_pdf("2.pdf", lab_page(title="LABORATORIO DOS")),
             make_pdf("3.pdf", lab_page(title="LABORATORIO TRES"))]
    code, text, _ = docket(tmp_path, *files, fake=fake, environ=MODEL)
    assert code == 5 and text.count("## Results") == 1 and text.count("it could not be reached") == 4
    assert len(fake.requests) == 4  # the third file is not tried


def test_an_endpoint_outside_the_network_still_stops_everything(good, make_pdf, tmp_path, monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr("test_lab_plaza_caparra.local_resolver",
                        lambda host, port: [(2, 1, 6, "", ("93.184.215.14", port))])
    code, text, _ = docket(tmp_path, good, make_pdf("other.pdf", lab_page()), fake=fake, environ=MODEL)
    assert (code, text, fake.requests) == (2, "", [])


# ---------------------------------------------------------------- "~$" files in a folder

def test_a_lock_file_is_skipped_but_a_real_pdf_is_not(make_pdf, tmp_path):
    folder = tmp_path / "visit"
    make_pdf("a.pdf", folder=folder)
    make_pdf("~$real.pdf", folder=folder)
    broken(folder, "~$a.pdf", b"\x08A Name" + b" " * 150)
    assert sorted(p.name for p in collect_inputs([str(folder)])) == ["a.pdf", "~$real.pdf"]
