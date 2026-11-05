"""M1: opening, checking, fingerprinting and reading PDFs (spec section 5)."""
import hashlib

import pytest

from conftest import lab_page, scanned_page, text_page
from md_visit_docket.collect import InputError
from md_visit_docket.pdftext import read_all, read_pdf


def _line_with(text, word):
    found = [line for line in text.splitlines() if word in line]
    assert len(found) == 1, (word, found)
    return found[0]


def test_lab_row_stays_on_one_line(make_pdf):
    doc = read_pdf(make_pdf("labs.pdf", lab_page()))
    line = _line_with(doc.pages[0], "Glucosa")
    for value in ("104", "mg/dL", "70-99", "H"):
        assert value in line
    assert "0.9" in _line_with(doc.pages[0], "Creatinina")
    assert "Alto" in _line_with(doc.pages[0], "Hemoglobina A1c")


def test_text_is_kept_page_by_page(make_pdf):
    doc = read_pdf(make_pdf("two.pdf", text_page(["first page words here"]),
                            text_page(["second page words here"])))
    assert doc.page_count == 2 and len(doc.pages) == 2
    assert "first page" in doc.pages[0] and "first page" not in doc.pages[1]
    assert "second page" in doc.pages[1]


def test_fingerprint_is_sha256_of_the_file(make_pdf):
    path = make_pdf("labs.pdf")
    assert read_pdf(path).sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_scanned_page_has_no_text_layer(make_pdf):
    doc = read_pdf(make_pdf("scan.pdf", scanned_page()))
    assert doc.page_count == 1
    assert doc.has_text_layer is False


def test_a_little_text_is_still_no_text_layer(make_pdf):
    doc = read_pdf(make_pdf("stamp.pdf", text_page(["Page 1 of 1"])))
    assert doc.has_text_layer is False


def test_lab_page_has_a_text_layer(make_pdf):
    assert read_pdf(make_pdf("labs.pdf")).has_text_layer is True


def test_owner_password_only_opens(make_encrypted_pdf):
    path = make_encrypted_pdf("portal.pdf", user_password="", owner_password="owner")
    doc = read_pdf(path)
    assert doc.has_text_layer
    assert "Glucosa" in doc.pages[0]


def test_user_password_is_refused(make_encrypted_pdf):
    path = make_encrypted_pdf("locked.pdf", user_password="secret",
                              owner_password="owner")
    with pytest.raises(InputError, match="password-protected"):
        read_pdf(path)


def test_not_a_pdf(tmp_path):
    path = tmp_path / "fake.pdf"
    path.write_text("this is plain text, not a PDF")
    with pytest.raises(InputError, match="fake.pdf: not a PDF"):
        read_pdf(path)


def test_zero_pages(make_empty_pdf):
    with pytest.raises(InputError, match="has no pages"):
        read_pdf(make_empty_pdf("empty.pdf"))


def test_missing_file(tmp_path):
    with pytest.raises(InputError, match="not found"):
        read_pdf(tmp_path / "gone.pdf")


def test_every_bad_file_is_reported(make_pdf, tmp_path):
    good = make_pdf("good.pdf")
    fake = tmp_path / "fake.pdf"
    fake.write_text("plain text")
    missing = tmp_path / "missing.pdf"
    with pytest.raises(InputError) as caught:
        read_all([good, fake, missing])
    message = str(caught.value)
    assert "fake.pdf: not a PDF" in message
    assert "missing.pdf: not found" in message
    assert "good.pdf" not in message


def test_reading_never_changes_the_file(make_pdf, make_encrypted_pdf):
    paths = [make_pdf("labs.pdf"),
             make_encrypted_pdf("portal.pdf", user_password="",
                                owner_password="owner")]
    before = [p.read_bytes() for p in paths]
    read_all(paths)
    assert [p.read_bytes() for p in paths] == before
