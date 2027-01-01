"""The Plaza Caparra template, alone and inside the docket, on invented pages
only. Every value, number and date here is made up."""
import datetime

import pytest

from caparra_pages import HEAD, KEYS, PAGES, caparra_page, line
from conftest import FakeModel, invisible_text, local_resolver, picture, scanned_page, text_page
from md_visit_docket import cli, templates
from md_visit_docket.classify import _from_report
from md_visit_docket.pdftext import read_pdf
from md_visit_docket.templates import NotReadable, NotThisLab
from md_visit_docket.templates import lab_plaza_caparra as lab
from md_visit_docket.templates.__main__ import main as try_templates
from md_visit_docket.templates.common import text_lines

FIELDS = ("test_name", "value", "unit", "low", "high")
MODEL = {"PEPA_DOCKET_MODEL": "test-model"}
BAD = "GLUCOSE.................MG/DL........      104  [ * ]        70       99"
GUIDES = ["DIABETIC..................%............... >6.4%",
          "PREDIABETES...............%...............5.7 - 6.4)",
          "NORMAL VALUE..............%............... <5.7"]
GOOD = "HEMOGLOBIN..............G/DL.........    14.10  [ * ]     12.00    18.00"
TWO_DOTS = "ESTIMATED AVERAGE GLUCOSE..eAg...mg/dL..  101.50  [  *]     70.00   126.00"


@pytest.fixture
def report(make_pdf):
    """Print pages (lists of lines) in the lab's frame."""
    def make(*pages, change=None):
        return make_pdf("invented.pdf", *(caparra_page(p, change) for p in pages))
    return make


def one(report, line):
    """Read a report holding this line and a good one. Returns (row or None, reason or None)."""
    got = lab.read(report([GOOD, line]))
    assert got.rows[0]["test_name"] == "HEMOGLOBIN"
    return (got.rows[1] if got.rows[1:] else None), (got.flagged[0]["reason"] if got.flagged else None)


# ---------------------------------------------------------------- whole reports

@pytest.mark.parametrize("name", list(PAGES))
def test_every_invented_row_is_read_exactly(report, name):
    pages = [[r if isinstance(r, str) else line(*r) for r in page] for page in PAGES[name]]
    got = lab.read(report(*pages))
    # A last dot in a name ("PHOS.") cannot be told from the dots that follow it, so it is not copied.
    want = [{**dict(zip(KEYS, r)), "test_name": r[0].rstrip("."), "page": str(n)}
            for n, page in enumerate(PAGES[name], 1) for r in page if not isinstance(r, str)]
    assert got.flagged == []
    assert [[r[f] for f in (*FIELDS, "page")] for r in got.rows] == \
           [[r[f] for f in (*FIELDS, "page")] for r in want]


def test_lab_and_order_date(report):
    got = lab.read(report([GOOD]))
    assert (got.lab, got.date, got.date_printed, got.date_label) == (
        "Laboratorio Clinico Plaza Caparra, Inc", "2031-03-05", "MAR 5,2031", "Ordered On")
    assert got.template == "lab-plaza-caparra-v1" and got.flagged == []


def test_the_three_known_faults(report):
    got = lab.read(report(["GLYCOHEMOGLOBIN", GOOD, *GUIDES, TWO_DOTS]))
    assert [r["test_name"] for r in got.rows] == ["HEMOGLOBIN", "ESTIMATED AVERAGE GLUCOSE..eAg"]
    assert [got.rows[1][f] for f in FIELDS[1:]] == ["101.50", "mg/dL", "70.00", "126.00"]
    assert got.flagged == []
    other = [t for _, t in got.other]
    assert all(g in other for g in GUIDES) and any("INVENTED STREET" in t for t in other)


def test_no_line_disappears(report):
    path = report([GOOD, "A HEADING", *GUIDES, "ODD THING...............ZZZ..........   5.0  [ * ]   1.0   9.0"])
    got = lab.read(path)
    kept = [t for _, t in got.other] + [r["printed_line"] for r in got.rows] + [f["printed_line"] for f in got.flagged]
    assert sorted(kept) == sorted(t for _, t in text_lines(path))


# ---------------------------------------------------------------- stopping

@pytest.mark.parametrize("change, why", [
    ({"Laboratorio Clinico Plaza Caparra, Inc": "Some Other Lab, Inc"}, "lab's name"),
    ({"Normal Range": "Notes"}, "column headings"),
    ({"MAR 5,2031": "          "}, "no single date"),
    ({"MAR 5,2031": "FEB 30,2031"}, "not a real date"),
    ({"MAR 5,2031  8:15AM": "MAR 5,2031 MAR 6,2031"}, "no single date"),
    ({"Ordered On": "Printed On"}, "no single date"),
])
def test_stops_when_the_layout_does_not_match(report, change, why):
    with pytest.raises(NotReadable, match=why):
        lab.read(report([GOOD], change=change))


def test_stops_on_a_scan(make_pdf):
    with pytest.raises(NotReadable, match="scan"):
        lab.read(make_pdf("scan.pdf", scanned_page()))


def test_another_lab_is_not_this_lab(make_pdf):
    with pytest.raises(NotThisLab, match="lab's name"):
        lab.read(make_pdf("other.pdf"))


def test_stops_when_there_are_no_tests(report):
    with pytest.raises(NotReadable, match="no tests"):
        lab.read(report(["NOTHING HERE"]))


# ---------------------------------------------------------------- flagging one line and keeping the rest

@pytest.mark.parametrize("line, why", [
    ("GLUCOSE.................MG/DL........      104  [ * ]        70       99", "asterisk disagrees"),
    ("GLUCOSE.................MG/DL........       88  [ ]*         70       99", "asterisk disagrees"),
    ("GLUCOSE.................MG/DL........       88  *[ ]         70       99", "asterisk disagrees"),
    ("KETONES.................MG/DL........ NEGATIVE  [ ]*   NEGATIVE", "asterisk disagrees"),
    ("GLUCOSE.................MG/DL........       88  [   ]        70       99", "brackets"),
    ("GLUCOSE.................MG/DL........       88  [ * ]*       70       99", "brackets"),
    ("GLUCOSE.................MG/DL........       88  [ * ]        99       70", "upside down"),
    ("GLUCOSE.................MG/DL........       88  [ * ]        70", "only one number"),
    ("GLUCOSE.................MG/DL........       88  [ * ]        70   99   120", "range not recognized"),
    ("GLUCOSE.................MG/DL........       8B  [ * ]        70       99", "result not recognized"),
    ("GLUCOSE.................MG/DL........           [ * ]        70       99", "no result"),
    ("GLUCOSE.................ZZZ..........       88  [ * ]        70       99", "unit not recognized"),
    ("GLUCOSE......FASTING....MG/DL........       88  [ * ]        70       99", "cannot be told apart"),
    ("SOMETHING LONG CHOMG/DL..............       88  [ * ]        70       99", "cannot be told apart"),
    ("DESIRABLE...............MG/DL........     <200", "guide line"),
    ("COMMENT.................MG/DL........  SEE THE NOTE", "result not recognized"),
    ("SOMETHING.................................45", "touches the dots"),
    ("GLUCOSE                 MG/DL              88          70       99", "no dots"),
])
def test_a_line_that_is_not_safe_is_flagged_and_the_rest_is_kept(report, line, why):
    row, reason = one(report, line)
    assert row is None and why in reason


@pytest.mark.parametrize("line, want", [
    ("LYMPHOCYTES................x 10^3......     2.01  [ * ]      1.20     5.60", ("2.01", "x 10^3", "1.20", "5.60")),
    ("LYMPHOCYTES................x 10^3......     6.01  [   ]*     1.20     5.60", ("6.01", "x 10^3", "1.20", "5.60")),
    ("PH......................................  6.5     5.0 - 8.0", ("6.5", "", "5.0 - 8.0", "")),
    ("GRAVITY..................................  1.012    1.005 - 1.030", ("1.012", "", "1.005 - 1.030", "")),
    ("UROBILINOGEN................EU/DL.......  TRACE    0.2 - 1.0 EU/dL", ("TRACE", "EU/DL", "0.2 - 1.0 EU/dL", "")),
    ("WBC.........................PER HPF.....  3-4      0-5 /HPF", ("3-4", "PER HPF", "0-5 /HPF", "")),
    ("RBC.........................PER HPF.....  NONE SEEN   0-2 /HPF", ("NONE SEEN", "PER HPF", "0-2 /HPF", "")),
    ("FILTRATION RATE.............ML/min......  >95.00  [   ]", (">95.00", "ML/min", "", "")),
])
def test_forms_seen_on_the_lab_pages(report, line, want):
    row, reason = one(report, line)
    assert reason is None and tuple(row[f] for f in FIELDS[1:]) == want


@pytest.mark.parametrize("line, why", [
    ("FILTRATION RATE.............ML/min......  >95.00  [   ]     95.00   140.00", "brackets"),
    ("FILTRATION RATE.............ML/min......  >95.00", "guide line"),
    ("LYMPHOCYTES................x 10^3......     6.01  [ * ]      1.20     5.60", "asterisk disagrees"),
    ("PH......................................  6.5  [ ]*  5.0 - 8.0", "asterisk disagrees"),
    ("PH......................................  6.5     8.0 - 5.0", "upside down"),
    ("PH......................................  6.5     5.0 - 8.0)", "range not recognized"),
    ("WBC.........................PER HPF.....  3-4      0-5 /LPF", "another unit"),
    ("WBC.........................PER DAY.....  3-4      0-5", "unit not recognized"),
    ("SOME GUIDE..................%...........  5.7 - 6.4)", "result not recognized"),
    ("SOME GUIDE..................%...........  5.7 - 6.4", "result not recognized"),
    ("SOME GUIDE..................%...........  >6.4%", "result not recognized"),
])
def test_the_added_forms_stay_strict(report, line, why):
    row, reason = one(report, line)
    assert row is None and why in reason


def test_a_test_below_the_table_is_flagged(report):
    got = lab.read(report([GOOD, "TEST PERFORMED BY: X", GOOD]))
    assert len(got.rows) == 1 and got.flagged[0]["reason"] == "outside the table of results"


def test_a_page_without_the_frame_is_flagged_not_read(make_pdf):
    loose = [line(*r) for r in PAGES["dotted"][0]]
    got = lab.read(make_pdf("mixed.pdf", caparra_page([GOOD]), text_page(loose), scanned_page()))
    assert len(got.rows) == 1
    assert [f["page"] for f in got.flagged] == ["2"] * 10 + ["3"]


@pytest.mark.parametrize("line, value", [
    ("CHOLESTEROL.............MG/DL........    1,231  [ ]*        100      200", "1,231"),
    ("PROTEIN C...............MG/L.........     <0.5  [ * ]     <5.0", "<0.5"),
    ("HDL.....................MG/DL........       38  *[ ]       >40", "38"),
    ("GLUCOSE.................MG/DL........       99  [ * ]        70       99", "99"),
    ("CASTS.................../LPF.........        0  [ * ]         0        0", "0"),
])
def test_numbers_the_asterisk_check_must_accept(report, line, value):
    row, reason = one(report, line)
    assert reason is None and row["value"] == value


# ---------------------------------------------------------------- the screen

def test_the_screen_shows_no_names_or_results(report, capsys):
    assert try_templates([str(report([GOOD, BAD]))]) == 0
    assert capsys.readouterr().out == ("lab-plaza-caparra-v1: tests read: 1   lines not read: 1\n"
                                       "  page 1: asterisk disagrees with the range\n")


def test_the_screen_says_when_it_is_a_scan(make_pdf, capsys):
    def scanned_report(pdf):
        picture(pdf)
        invisible_text(pdf, [*HEAD, GOOD])
    assert try_templates([str(make_pdf("scan.pdf", scanned_report))]) == 1
    shown = capsys.readouterr()
    assert shown.out == "" and shown.err == "stopped: the file is a scan\n"


def test_the_screen_says_when_no_template_fits(make_pdf, capsys):
    assert try_templates([str(make_pdf("other.pdf"))]) == 1
    assert "no template recognizes" in capsys.readouterr().err


# ---------------------------------------------------------------- choosing a template

class Stand_in:
    """A template that gives this answer."""
    def __init__(self, answer):
        self.answer = answer

    def read(self, path):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_the_first_template_that_can_read_it_is_used(monkeypatch):
    use = lambda *answers: monkeypatch.setattr(templates, "TEMPLATES", [Stand_in(a) for a in answers])
    use(NotThisLab("x"), "read by the second")
    assert templates.read_with_template("any") == "read by the second"
    use(NotReadable("names the lab, other layout"), "read by the second")
    assert templates.read_with_template("any") == "read by the second"
    use(NotThisLab("x"), NotThisLab("y"))
    assert templates.read_with_template("any") is None
    use(NotReadable("first reason"), NotThisLab("y"))
    with pytest.raises(NotReadable, match="first reason"):
        templates.read_with_template("any")


# ---------------------------------------------------------------- the docket

def docket(tmp_path, *paths, fake=None, environ=None):
    """Run the command. By default there is no model name, and any request would be seen."""
    fake, out = fake or FakeModel(), tmp_path / "docket.md"
    code = cli.main([*map(str, paths), "-o", str(out)], now=datetime.datetime(2031, 3, 9, 8, 0),
                    http=fake.client(), resolve=local_resolver, environ=environ or {})
    return code, (out.read_text() if out.exists() else ""), fake


def test_a_recognized_report_needs_no_model(make_pdf, tmp_path):
    glued = [line(*r) for r in PAGES["glued"][0]]  # some names run straight into the unit
    body = [GOOD, *glued, "COLOR...................................   AMBER"]
    path = make_pdf("labs.pdf", caparra_page(body), caparra_page([GOOD]))
    before = path.read_bytes()
    code, text, fake = docket(tmp_path, path)
    assert code == 0 and fake.requests == [] and path.read_bytes() == before
    assert ("| 1 | labs.pdf | (not read) | MAR 5,2031 (Ordered On) "
            "| Laboratorio Clinico Plaza Caparra, Inc | 2 | Transcribed |") in text
    assert "Read by the lab template lab-plaza-caparra-v1, without a model." in text
    assert "| HEMOGLOBIN | 14.10 | G/DL | 12.00 - 18.00 | (none printed) | 1 |" in text
    assert "| HEMOGLOBIN | 14.10 | G/DL | 12.00 - 18.00 | (none printed) | 2 |" in text
    assert "| COLOR | AMBER | (not printed) | (not printed) | (none printed) | 1 |" in text
    assert text.index("| HIGH DENSITY LIPOPRO CHO | 38 | MG/DL | 40 - 60 |") < text.index("## Rejected")
    assert "Not complete" not in text and "## Rejected\nNone." in text
    assert "Model: (not called) · Prompts: (none) · Templates: lab-plaza-caparra-v1 · Generated" in text


def test_lines_not_read_are_announced_beside_the_results(make_pdf, tmp_path):
    path = make_pdf("labs.pdf", caparra_page([GOOD, BAD]), scanned_page())
    code, text, _ = docket(tmp_path, path)
    results, rejected = text.split("## Rejected")
    assert code == 0  # the file has text; its scanned page is announced
    assert "| Transcribed; 2 items not read, see pages 1, 2 |" in results
    assert "**Not complete: 2 items not read, see pages 1, 2.** See Rejected, below." in results
    assert "104" not in results
    assert "not read: asterisk disagrees with the range |" in rejected and "GLUCOSE" in rejected
    assert "| labs.pdf | 2 | Page | not read: no text on this page: it may be a scan |" in rejected


def test_nothing_read_does_not_say_nothing_found(make_pdf, tmp_path):
    _, text, _ = docket(tmp_path, make_pdf("labs.pdf", caparra_page([BAD])))
    assert "No test results could be read." in text and "No test results found." not in text


def test_a_known_lab_that_cannot_be_read_does_not_go_to_the_model(make_pdf, tmp_path):
    path = make_pdf("labs.pdf", caparra_page([GOOD], {"Ordered On": "Printed On"}))
    code, text, fake = docket(tmp_path, path, environ=MODEL)
    assert code == 0 and fake.requests == []
    assert ("| (not read) | (not read) | (not read) | 1 "
            "| Not transcribed: no single date under 'Ordered On' |") in text
    assert "## Results" not in text and "Templates:" not in text


def test_only_the_other_document_goes_to_the_model(make_pdf, tmp_path):
    known, other = make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf")
    code, text, fake = docket(tmp_path, known, other, environ=MODEL)
    assert code == 0 and len(fake.chat_bodies) == 2
    assert all("HEMOGLOBIN" not in b["messages"][1]["content"] for b in fake.chat_bodies)
    assert text.index("## Results \u2014 1.pdf") < text.index("## Results \u2014 2.pdf")
    assert text.count("without a model") == 1
    assert "Model: fake-model-1" in text and "Templates: lab-plaza-caparra-v1" in text


def test_the_model_is_still_required_for_other_documents(make_pdf, tmp_path, capsys):
    known, other = make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf")
    code, text, fake = docket(tmp_path, known, other)
    assert (code, text, fake.requests) == (2, "", [])
    assert "no model name" in capsys.readouterr().err


def test_a_row_not_on_its_printed_line_is_rejected(make_pdf):
    doc = read_pdf(make_pdf("labs.pdf", caparra_page([GOOD])))
    got = lab.read(doc.path)
    got.rows[0]["value"] = "41.10"
    result = _from_report(doc, got)
    assert result.results == [] and len(result.rejected) == 1
    assert result.notice == "1 item not read, see page 1"
