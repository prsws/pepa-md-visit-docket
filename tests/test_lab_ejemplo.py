"""The example of docs/how-to-make-a-template.md, on invented pages only. It is
not one of the docket's templates: it is connected here, only for these tests,
with the lines that step 6 of the guide gives."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

from conftest import scanned_page
from md_visit_docket import cli, templates
from md_visit_docket.codes import REASONS
from md_visit_docket.templates import NotReadable, NotThisLab
from md_visit_docket.templates.common import text_lines

DOCS = Path(__file__).parents[1] / "docs"
_spec = importlib.util.spec_from_file_location("lab_ejemplo", DOCS / "example" / "lab_ejemplo.py")
lab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lab)

COLUMNS = (72, 260, 350, 430)
TOP = ["Laboratorio Ejemplo", "Paciente: PERSONA INVENTADA", "Fecha de toma: 05/03/2031",
       ("Prueba", "Resultado", "Unidad", "Referencia")]
GOOD = ("Glucosa", "88", "mg/dL", "70 - 99")
ROWS = ["QUÍMICA", GOOD, ("Creatinina", "0.94", "mg/dL", "0.70 - 1.30"), ("Cetonas", "Negativo", "mg/dL", "Negativo")]


def page(*lines, top=TOP, bottom=("Fin del informe",)):
    """Draws text, and rows column by column, as the lab prints them."""
    def draw(pdf):
        y = 720
        for line in (*top, *lines, *bottom):
            for x, text in zip(COLUMNS, [line] if isinstance(line, str) else line):
                pdf.drawString(x, y, text)
            y -= 18
    return draw


def new_reason(start):
    """The line that the guide says to add, as {code: words}."""
    guide = (DOCS / "how-to-make-a-template.md").read_text()
    (line,) = re.findall(rf'`("{re.escape(start)}[^`]*),`', guide)
    return json.loads("{" + line + "}")


@pytest.fixture(autouse=True)
def connected(monkeypatch):
    for code, words in new_reason("line_").items():
        monkeypatch.setitem(REASONS, code, words)
    monkeypatch.setattr(templates, "TEMPLATES", (*templates.TEMPLATES, lab))


@pytest.fixture
def docket(make_pdf, tmp_path):
    """docket(page, ...) -> the exit code and the docket's text."""
    def make(*pages):
        out = tmp_path / "docket.md"
        code = cli.main([str(make_pdf("invented.pdf", *pages)), "-o", str(out), "--force"])
        return code, out.read_text()
    return make


@pytest.fixture
def read(make_pdf):
    return lambda *pages: lab.read(make_pdf("invented.pdf", *pages))


def test_every_row_is_read_exactly(read):
    got = read(page(*ROWS))
    assert [(r["test_name"], r["value"], r["unit"], r["low"]) for r in got.rows] == ROWS[1:]
    assert (got.patient, got.date, got.date_printed) == ("PERSONA INVENTADA", "2031-03-05", "05/03/2031")
    assert got.flagged == [] and got.notes == []


@pytest.mark.parametrize("row, code", [
    (("Glucosa", "88", "", "70 - 99"), "line_other_columns"),
    (("Glucosa", "8B", "mg/dL", "70 - 99"), "line_value_unknown"),
    (("Glucosa", "88", "zzz", "70 - 99"), "line_unit_unknown"),
    (("Glucosa", "88", "mg/dL", "70"), "line_range_unknown"),
    (("123", "88", "mg/dL", "70 - 99"), "test_name_missing"),
])
def test_an_unsafe_line_is_flagged_and_the_rest_is_kept(read, row, code):
    got = read(page(GOOD, row))
    assert [r["test_name"] for r in got.rows] == ["Glucosa"]
    assert [f["reason"].code for f in got.flagged] == [code]


@pytest.mark.parametrize("old, new, code", [
    (TOP[3], ("Prueba", "Unidad", "Resultado", "Referencia"), "report_other_layout"),
    (TOP[2], "Fecha: 05/03/2031", "report_no_single_date"),
    (TOP[2], "Fecha de toma: 31/02/2031", "report_date_not_real"),
])
def test_another_layout_is_refused(read, old, new, code):
    with pytest.raises(NotReadable) as stop:
        read(page(GOOD, top=[new if line == old else line for line in TOP]))
    assert stop.value.reason.code == code


def test_another_lab_is_left_for_the_others(read):
    with pytest.raises(NotThisLab):
        read(page(GOOD, top=["Laboratorio Ejemplo del Sur", *TOP[1:]]))


def test_two_patients_are_refused(read):
    other = [TOP[0], "Paciente: OTRO NOMBRE", *TOP[2:]]
    with pytest.raises(NotReadable) as stop:
        read(page(GOOD), page(GOOD, top=other))
    assert stop.value.reason.code == "report_many_patients"


def test_no_line_disappears(make_pdf):
    path = make_pdf("invented.pdf", page(*ROWS, ("Sodio", "141"), "Muestra hemolizada", bottom=("Fin del informe", "Nota")))
    got = lab.read(path)
    kept = [t for _, t in got.other] + [x["printed_line"] for x in got.rows + got.flagged]
    assert sorted(kept) == sorted(t for _, t in text_lines(path))
    assert [n["text"] for n in got.notes] == ["Muestra hemolizada", "Nota"]


def test_pages_that_are_not_read_are_announced(read):
    got = read(page(GOOD), page(GOOD), scanned_page(), page("Otra cosa", top=()))
    assert len(got.rows) == 1
    assert [f["reason"].code for f in got.flagged] == ["page_repeated", "page_no_text", "page_other_layout"]


def test_the_docket_uses_it_without_a_model(docket):
    code, text = docket(page(*ROWS))
    assert code == 0 and "lab-ejemplo-v1" in text and "| Glucosa | 88 | mg/dL | 70 - 99 |" in text


def test_two_dates_are_refused(read):
    later = [line if line != TOP[2] else "Fecha de toma: 06/03/2031" for line in TOP]
    with pytest.raises(NotReadable) as stop:
        read(page(GOOD), page(GOOD, top=later))
    assert stop.value.reason.code == "report_no_single_date"


def test_what_is_odd_about_a_page_is_announced(read):
    got = read(page(GOOD), page(ROWS[2], top=[TOP[0], "INFORME PRELIMINAR", *TOP[2:]], bottom=("Fin del informe", GOOD)))
    assert [f["reason"].code for f in got.flagged] == ["page_no_patient", "line_outside_table"]
    assert [n["text"] for n in got.notes] == ["PRELIMINAR"]


# ---------------------------------------------------------------- what the guide says

def test_the_guide_gives_the_same_words_for_both_files():
    assert {f"reason.{code}": words for code, words in new_reason("line_").items()} == new_reason("reason.")


def change(**fields):
    return lambda report: report.rows[0].update(fields)


def lose(report):
    report.other.append((1, report.rows.pop(0)["printed_line"]))


@pytest.mark.parametrize("mistake, noticed, shown", [
    (change(value="77"), True, "not on the printed line"),
    (lambda report: setattr(report, "patient", "NOBODY HERE"), True, "(not read)"),
    (change(value="8"), False, "| Glucosa | 8 | mg/dL | 70 - 99 |"),
    (change(value="70 - 99", low="88"), False, "| Glucosa | 70 - 99 | mg/dL | 88 |"),
    (lose, False, ""),
    (lambda report: setattr(report, "date_printed", "09/09/2039"), False, "09/09/2039"),
])
def test_what_the_docket_notices_of_a_wrong_template(docket, monkeypatch, mistake, noticed, shown):
    """The table in step 7. If one of these changes, the guide must too."""
    right = lab.read

    def wrong(path):
        report = right(path)
        mistake(report)
        return report
    monkeypatch.setattr(lab, "read", wrong)
    code, text = docket(page(*ROWS))
    assert code == 0 and shown in text and "NOBODY" not in text
    said = "not read" in text
    assert said == noticed
    if mistake is lose:
        assert "Glucosa" not in text
