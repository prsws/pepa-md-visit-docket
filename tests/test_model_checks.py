"""What the model mixes up or leaves out. Every page and answer is invented."""
import pytest

from caparra_pages import PAGES, line
from conftest import LAB_PAGE_ROWS, NO_ROWS, FakeModel, lab_page, text_page
from md_visit_docket.endpoint import ModelClient
from md_visit_docket.extractors.lab import LabExtractor
from md_visit_docket.pdftext import read_pdf
from md_visit_docket.schemas import LabRow
from md_visit_docket.verify import check_row, lines_left_out

PAGE = """
   INVENTED GLUCOSE TEST......MG/DL........ 104 [ ]*       70       99
   Creatinina            0.9     mg/dL    0.7-1.3
   NITRITE                 POSITIVE       NEGATIVE
   PROTEIN             TRACE     MG/DL    NEGATIVE
   Sodio    141   mmol/L   136-145   *
"""


def check(name, value, unit=None, reference_range=None, flag=None):
    return check_row(LabRow(test_name=name, value=value, unit=unit,
                            reference_range=reference_range, flag=flag), PAGE)


def test_complete_rows_pass():
    assert check("INVENTED GLUCOSE TEST", "104", "MG/DL", "70 99") is None
    assert check("Creatinina", "0.9", "mg/dL", "0.7-1.3") is None
    assert check("NITRITE", "POSITIVE", None, "NEGATIVE") is None
    assert check("PROTEIN", "TRACE", "MG/DL", "NEGATIVE") is None


@pytest.mark.parametrize("row, reason", [
    (("INVENTED GLUCOSE TEST", "99", "MG/DL", "70 99"), "is not where the result"),
    (("INVENTED GLUCOSE TEST", "70", "MG/DL", "99"), 'not copied: "104"'),
    (("INVENTED GLUCOSE TEST", "99", "MG/DL"), 'not copied: "104 70"'),
    (("INVENTED GLUCOSE TEST", "70 99", "MG/DL"), "more than one number"),
    (("INVENTED GLUCOSE TEST", "104", "MG/DL", "70"), 'not copied: "99"'),
    (("INVENTED GLUCOSE TEST", "104", "MG/DL"), 'not copied: "70 99"'),
    (("INVENTED GLUCOSE TEST", "104", None, "70 99"), 'not copied: "MG/DL"'),
    (("TEST", "104", "MG/DL", "70 99"), 'not copied: "INVENTED GLUCOSE"'),
    (("INVENTED", "104", "MG/DL", "70 99"), 'not copied: "GLUCOSE TEST"'),
    (("Creatinina", "0.7-1.3", "mg/dL", "0.9"), "is not where the result"),
    (("Creatinina", "mg/dL", "0.9", "0.7-1.3"), "is a unit"),
    (("Creatinina", "0.9", "0.7-1.3", "mg/dL"), "is not a unit"),
    (("Creatinina", "0.9", "mg/dL", None, "0.7-1.3"), "is not a flag"),
    (("NITRITE", "NEGATIVE", None, "POSITIVE"), "is not where the result"),
    (("NITRITE", "NEGATIVE"), 'not copied: "POSITIVE"'),
    (("NITRITE POSITIVE", "NEGATIVE"), "is not where the result"),
    (("Sodio", "141", "mmol/L", "136-145"), 'not copied: "*"'),
])
def test_mixed_up_rows_are_rejected(row, reason):
    assert reason in (check(*row) or "accepted")


def extract(make_pdf, rows, *pages):
    fake = FakeModel(lab_replies=[{"rows": rows}])
    client = ModelClient("http://192.168.10.5:7999/v1", "test-model", fake.client())
    return LabExtractor().extract(read_pdf(make_pdf("labs.pdf", *(pages or (lab_page(),)))), client)


GLUCOSE, CREATININE, A1C = LAB_PAGE_ROWS["rows"]
LEFT_OUT = "the model did not copy it: it may be a test"


@pytest.mark.parametrize("rows, missing", [
    ([GLUCOSE, A1C], ["Creatinina"]), ([CREATININE, A1C], ["Glucosa"]),
    ([GLUCOSE, CREATININE], ["Hemoglobina A1c"]), ([], ["Glucosa", "Creatinina", "Hemoglobina A1c"])])
def test_a_test_left_out_is_listed(make_pdf, rows, missing):
    result = extract(make_pdf, rows)
    assert len(result.rows) == len(rows) and {r.reason for r in result.rejected} == {LEFT_OUT}
    assert [r.what[6:6 + len(m)] for r, m in zip(result.rejected, missing, strict=True)] == missing


def test_a_rejected_row_is_listed_once_and_does_not_block_the_right_one(make_pdf):
    wrong = {**GLUCOSE, "value": "99"}
    result = extract(make_pdf, [wrong, CREATININE, A1C])
    assert len(result.rows) == 2 and [r.what for r in result.rejected] == ['Row "Glucosa"']
    result = extract(make_pdf, [wrong, GLUCOSE, CREATININE, A1C])
    assert len(result.rows) == 3 and len(result.rejected) == 1


def test_a_row_given_twice_is_kept_once(make_pdf):
    result = extract(make_pdf, [GLUCOSE, GLUCOSE, CREATININE, A1C])
    assert [r.test_name for r in result.rows] == ["Glucosa", "Creatinina", "Hemoglobina A1c"]
    assert [r.reason for r in result.rejected] == ['the line of "Glucosa" was already copied']


def test_a_test_in_words_between_two_others_is_listed(make_pdf):
    rows = [("Glucosa", "104", "mg/dL", "70-99", "H"), ("Nitritos", "Negativo", "", "Negativo", ""),
            ("Creatinina", "0.9", "mg/dL", "0.7-1.3", "")]
    result = extract(make_pdf, [GLUCOSE, CREATININE], lab_page(rows=rows))
    assert [r.what for r in result.rejected] == ['Line "Nitritos Negativo Negativo"']


def test_what_is_not_a_test_is_not_listed():
    assert lines_left_out([
        "INVENTED LAB, 12 INVENTED STREET 34, SOMEWHERE PR 00926-1234", "Tel. 787-555-0123   Fax (787) 555-0124",
        "Birthdate 1/02/1903      Age 127      Page 1 of 2", "Collected: 2031-03-05   8:15   Room 4",
        "Test      Result      Units      Reference range", "HEMATOLOGY", "Patient number 1234567    Sex M"], set()) == []


@pytest.mark.parametrize("name", ["dotted", "groups", "spanish"])
def test_every_left_out_line_of_a_table_is_found(name):
    for page in PAGES[name]:
        lines = [row if isinstance(row, str) else line(*row) for row in page]
        assert lines_left_out(lines, set()) == [i for i, row in enumerate(page) if not isinstance(row, str)]


def test_a_page_with_nothing_to_copy_is_not_called_incomplete(make_pdf):
    result = extract(make_pdf, NO_ROWS["rows"], text_page(["Comments by an invented laboratory", "Nothing else here"]))
    assert result.rows == [] and result.rejected == []
