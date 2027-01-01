"""Each status and each reason has a fixed code, and what varies comes apart
from the text. conftest.py also checks every docket that any test makes.
Invented files only."""
import ast
import copy
from pathlib import Path

import pytest

import md_visit_docket
from aiic_pages import KNEE, aiic_page
from caparra_pages import caparra_page
from conftest import CLASSIFY_LAB, FakeModel, check_codes, lab_page, scan_with_text, scanned_page
from md_visit_docket import templates
from md_visit_docket.codes import REASONS, STATUSES, TRANSCRIBED, Coded, after, reason, status, transcribed
from md_visit_docket.docket import DocumentRow, RejectedItem
from md_visit_docket.templates import lab_plaza_caparra
from md_visit_docket.templates.common import Reading, Section
from test_lab_plaza_caparra import GOOD
from test_run import make

CODE = [p for p in Path(md_visit_docket.__file__).parent.rglob("*.py") if p.name != "codes.py"]


# --- the statuses, each from a real run ---

def only(result):
    (document,) = result.documents
    return document.row.status


def details(status):
    why = status.details.get("reason")
    return {**status.details, **({"reason": why.code} if why is not None else {})}


def test_every_status_comes_from_a_run_with_its_code(make_pdf, tmp_path, monkeypatch):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.4 broken")
    lab, scan = make_pdf("lab.pdf", caparra_page([GOOD])), make_pdf("scan.pdf", scanned_page())
    again = tmp_path / "again.pdf"
    again.write_bytes(lab.read_bytes())
    unknown = make_pdf("unknown.pdf")
    got = {
        "transcribed": only(make(lab)),
        "scan_no_text": only(make(scan)),
        "scan_hidden_text": only(make(make_pdf("hidden.pdf", scan_with_text(["INVENTED HIDDEN TEXT 12345"] * 5)))),
        "not_opened": only(make(bad)),
        "needs_model": only(make(unknown, model=None)),
        "model_output_invalid": only(make(unknown, fake=FakeModel(default="nonsense"))),
        "template_refused": only(make(make_pdf("x.pdf", aiic_page([l for l in KNEE if "IMPRESSION" not in l])))),
        "not_in_v1": only(make(unknown, fake=FakeModel(default=dict(CLASSIFY_LAB, doc_type="other")))),
        "same_file": make(lab, again).documents[1].row.status,
    }

    def other_text(path):
        return Reading("t", "c", "NOT ON THE PAGE", "d", "e", "f", "", [Section("Impression", "IMPRESSION", ["x"])])
    monkeypatch.setattr(templates, "TEMPLATES", [type("T", (), {"read": staticmethod(other_text)})])
    got["copy_mismatch"] = only(make(lab))
    monkeypatch.setattr(templates, "TEMPLATES", [type("T", (), {"read": staticmethod(lambda path: {}["private"])})])
    got["template_error"] = only(make(lab))

    assert set(got) == {TRANSCRIBED, *STATUSES}
    assert {name: s.code for name, s in got.items()} == {name: name for name in got}
    nothing = {"items": 0, "pages": [], "notes": 0, "document": 0, "name": ""}
    assert {name: details(s) for name, s in got.items() if s.details} == {
        "transcribed": nothing,
        "not_opened": {"reason": "file_damaged"},
        "needs_model": {"reason": "model_not_named"},
        "template_refused": {"reason": "reading_no_impression"},
        "template_error": {"kind": "KeyError"},
        "same_file": {"document": 1, "name": "lab.pdf"}}


def test_what_varies_in_transcribed_comes_apart(make_pdf):
    pages = caparra_page([GOOD, "SODIUM......MMOL/L....... [ * ] 136 145", "INVENTED COMMENT"])
    first, second = (make_pdf(f"{n}.pdf", pages, scanned_page()) for n in (1, 2))
    second.write_bytes(second.read_bytes() + b"\n% another file\n")
    result = make(first, second)
    want = {"items": 2, "pages": [1, 2], "notes": 1}
    assert result.documents[0].row.status.details == {**want, "document": 0, "name": ""}
    got = result.documents[1].row.status
    assert got.details == {**want, "document": 1, "name": "1.pdf"}
    assert got == ("Transcribed; 2 items not read, see pages 1, 2; 1 note by the lab; "
                   "same results as document 1 (1.pdf)")


@pytest.mark.parametrize("given, text", [
    ({}, "Transcribed"),
    ({"items": 1, "pages": [3]}, "Transcribed; 1 item not read, see page 3"),
    ({"items": 2, "pages": [3]}, "Transcribed; 2 items not read, see page 3"),
    ({"notes": 2}, "Transcribed; 2 notes by the lab"),
])
def test_the_text_of_transcribed(given, text):
    assert transcribed(**given) == text


# --- the reasons ---

def test_words_quoted_from_the_page_are_kept_apart(make_pdf):
    rows = {"rows": [{"test_name": "Glucosa", "value": "104", "unit": "mg/dL", "reference_range": "70-99", "flag": None},
                     {"test_name": "Creatinina {0}", "value": "0.9", "unit": None, "reference_range": None, "flag": None}]}
    result = make(make_pdf("1.pdf", lab_page()), fake=FakeModel(lab_default=rows))
    found = {item.reason.code: (item.reason, item.reason.details) for item in result.documents[0].rejected}
    assert found["line_not_all_copied"] == (
        'also printed on the line of "Glucosa" and not copied: "H"', {"test": "Glucosa", "left": "H"})
    assert found["test_name_not_on_page"] == (
        'test name "Creatinina {0}" not found on the page', {"test": "Creatinina {0}"})
    assert found["line_left_out"][1] == {}


def test_the_words_before_a_reason_do_not_change_its_code(make_pdf):
    page = caparra_page([GOOD])
    (item,) = make(make_pdf("1.pdf", page, page)).documents[0].rejected
    assert item.reason == "not read: the same page as page 1"
    assert item.reason.code == "page_repeated" and item.reason.details == {"page": 1}
    assert after("x: ", reason("file_locked")).code == "file_locked"


def test_a_code_survives_a_copy():
    """Data classes are copied when they are turned into dictionaries."""
    first = status("not_opened", reason=reason("file_locked"))
    second = copy.deepcopy(first)
    assert second == first and second.code == first.code and second.details["reason"].code == "file_locked"


def test_reasons_that_no_other_test_reaches(make_pdf, monkeypatch):
    lab = make_pdf("lab.pdf", caparra_page([GOOD, "SODIUM......MMOL/L....... NEGATIVE [ * ] 136 145"]))
    (item,) = make(lab).documents[0].rejected
    assert item.reason.code == "line_value_not_number"

    nameless = {"rows": [{"test_name": " ", "value": "104", "unit": None, "reference_range": None, "flag": None}]}
    rejected = make(make_pdf("1.pdf"), fake=FakeModel(lab_default=nameless)).documents[0].rejected
    assert rejected[0].reason.code == "test_name_missing"

    def misread(path):
        report = lab_plaza_caparra.read(path)
        report.rows[0]["value"] = "99.99"
        return report
    monkeypatch.setattr(templates, "TEMPLATES", [type("T", (), {"read": staticmethod(misread)})])
    assert make(lab).documents[0].rejected[0].reason.code == "line_not_as_printed"

    def refuse(path):
        raise PermissionError("private text")
    monkeypatch.setattr(Path, "read_bytes", refuse)
    assert only(make(lab)).details["reason"].code == "file_not_readable"


# --- nothing without a code ---

@pytest.mark.parametrize("make_call", [lambda: reason("new_one"), lambda: status("new_one")])
def test_a_code_that_is_not_in_the_tables_is_an_error(make_call):
    with pytest.raises(KeyError):
        make_call()


@pytest.mark.parametrize("bad_status, bad_reason", [
    ("Transcribed", reason("answer_invalid")),
    (Coded("Something new", "new_one"), reason("answer_invalid")),
    (status("template_refused", reason="a new text"), reason("answer_invalid")),
    (transcribed(), "a new text"),
])
def test_the_check_on_every_docket_notices_a_text_with_no_code(bad_status, bad_reason):
    good = [DocumentRow("1.pdf", 1, transcribed(), "a")], [RejectedItem("1.pdf", "1", "Page", reason("page_no_text"))]
    check_codes(*good)
    with pytest.raises(AssertionError):
        check_codes([DocumentRow("1.pdf", 1, bad_status, "a")], [RejectedItem("1.pdf", "1", "Page", bad_reason)])


def _calls():
    for path in CODE:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call):
                yield path.name, getattr(node.func, "id", getattr(node.func, "attr", "")), node.args


def _texts(node):
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def test_every_code_is_used_and_every_one_used_is_in_the_tables():
    """Also in the branches that no test reaches."""
    everything = {text for path in CODE for text in _texts(ast.parse(path.read_text()))}
    assert {*REASONS, *STATUSES} - everything == set()
    for where, name, args in _calls():
        table = {"reason": REASONS, "status": STATUSES}.get(name)
        if table and args and isinstance(args[0], ast.Constant):
            assert args[0].value in table, f"{where}: {args[0].value}"


def test_no_reason_is_written_outside_the_tables():
    """What refuses a document or a line must be given a reason with a code."""
    place = {"NotReadable": 0, "Unsafe": 0, "Unreadable": 1, "RejectedItem": 3, "flag": 1}
    seen = set()
    for where, name, args in _calls():
        if name in place:
            seen.add(name)
            why = args[place[name]]
            coded = isinstance(why, (ast.Name, ast.Attribute)) or (
                isinstance(why, ast.Call) and why.func.id in ("reason", "after"))
            assert coded, f"{where}:{why.lineno}: a reason with no code"
    assert seen == set(place)


def test_no_two_codes_have_the_same_words():
    for table in (REASONS, STATUSES):
        assert len(set(table.values())) == len(table)
