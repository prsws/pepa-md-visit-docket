"""Repeated documents and mixed patients, on invented pages only."""
import pytest

from aiic_pages import KNEE, TOP, aiic_page
from caparra_pages import caparra_page
from conftest import FakeModel, lab_page, scanned_page
from md_visit_docket.templates.common import same_person
from test_lab_plaza_caparra import GOOD, MODEL, TWO_DOTS, docket

ROE = {"DOE, INVENTED A.": "ROE, ANOTHER B."}


@pytest.mark.parametrize("a, b, want", [
    ("DOE, INVENTED A.", "DOE, INVENTED A (F)", True),
    ("DOE-ROE, INVENTED A.", "Doe Roe, Invented A", True),
    ("DOE ROE, INVENTED", "INVENTED DOE", True),
    ("DOE ROE, INVENTED", "INVENTED A. DOE", False),  # each has a word the other lacks
    ("PEÑA, INVENTADA", "PENA, INVENTADA M", True),
    ("DOE, INVENTED A.", "DOE, INVENTED ANNE", True),
    ("DOE, INVENTED A.", "ROE, ANOTHER B.", False),
    ("DOE, INVENTED A.", "DOE, INVENTED B.", False),
    ("DOE, INVENTED", "DOE, ANOTHER", False),
    ("DOE, I.", "DOE, INVENTED", False),  # not enough to be sure
])
def test_names_of_one_person(a, b, want):
    assert same_person(a, b) is want and same_person(b, a) is want


def test_different_patients_are_announced_first(make_pdf, tmp_path, capsys):
    code, text, _ = docket(tmp_path, make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf", aiic_page(KNEE)),
                           make_pdf("3.pdf", caparra_page([TWO_DOTS], ROE)))
    assert code == 0
    assert ("**More than one patient name is printed in these documents.** Check that they all belong to the same "
            "person:\n\n- DOE, INVENTED A.: document 1\n- DOE, INVENTED A (F): document 2\n"
            "- ROE, ANOTHER B.: document 3\n\n## Documents") in text
    shown = capsys.readouterr().out
    assert "Check: more than one patient name in these documents" in shown and "ROE" not in shown


def test_one_patient_written_two_ways_is_not_announced(make_pdf, tmp_path, capsys):
    _, text, _ = docket(tmp_path, make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf", aiic_page(KNEE)))
    assert "More than one patient" not in text and "Check:" not in capsys.readouterr().out


def test_the_same_file_twice_is_copied_once(make_pdf, tmp_path):
    first = make_pdf("1.pdf", caparra_page([GOOD]))
    copy = tmp_path / "copy.pdf"
    copy.write_bytes(first.read_bytes())
    _, text, _ = docket(tmp_path, first, copy)
    assert text.count("## Results") == 1
    assert "| Not repeated: the same file as document 1 (1.pdf) |" in text


def test_a_repeated_file_is_not_sent_to_the_model_again(make_pdf, tmp_path):
    first = make_pdf("1.pdf", lab_page())
    (tmp_path / "copy.pdf").write_bytes(first.read_bytes())
    fake = FakeModel()
    docket(tmp_path, first, tmp_path / "copy.pdf", fake=fake, environ=MODEL)
    assert len(fake.chat_bodies) == 2  # one to classify, one for the page


@pytest.mark.parametrize("section, one, two", [
    ("Results", caparra_page([GOOD]), caparra_page([GOOD], {"8:15AM": "9:30AM"})),
    ("Reading", aiic_page(KNEE), aiic_page(KNEE, footer="Created by mdTimeline (Electronic Health System) v9")),
])
def test_the_same_results_in_another_file_are_kept_and_announced(make_pdf, tmp_path, section, one, two):
    _, text, _ = docket(tmp_path, make_pdf("1.pdf", one), make_pdf("2.pdf", two))
    assert text.count(f"## {section}") == 2 and text.count("**The same results as document 1 (1.pdf).**") == 1
    assert "| Transcribed; same results as document 1 (1.pdf) |" in text


def test_other_results_are_not_called_the_same(make_pdf, tmp_path):
    other = aiic_page(KNEE, top=[*TOP[:3], "Date: MARCH 6, 2031", TOP[4]])
    _, text, _ = docket(tmp_path, make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf", caparra_page([TWO_DOTS])),
                        make_pdf("3.pdf", aiic_page(KNEE)), make_pdf("4.pdf", other))
    assert "same results as" not in text and "the same file" not in text


def test_a_page_the_model_was_not_given_is_announced(make_pdf, tmp_path):
    _, text, fake = docket(tmp_path, make_pdf("1.pdf", lab_page(), scanned_page()), environ=MODEL)
    assert "| Transcribed; 1 item not read, see page 2 |" in text
    assert "**Not complete: 1 item not read, see page 2.**" in text
    assert "| 1.pdf | 2 | Page | no text on this page: it may be a scan |" in text
