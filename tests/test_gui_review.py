"""Review, Save, Finish and "Change the sources". Invented files and a fake
model only."""
import datetime
import html
import re
from html.parser import HTMLParser

import pytest

from aiic_pages import KNEE, aiic_page
from caparra_pages import caparra_page
from conftest import CLASSIFY_LAB, FakeModel, lab_page, local_resolver, scanned_page
from md_visit_docket import cli
from md_visit_docket.codes import STATUSES, TRANSCRIBED, reason, status, transcribed
from md_visit_docket.docket import NONE_PRINTED, NOT_PRINTED, NOT_READ
from md_visit_docket.gui.review import GROUPS, ORDER, attention
from md_visit_docket.gui.runs import CHOOSING, IDLE, REVIEW, WAITING
from test_gui_reading import HTML, Gui, clock, files_left, lab, made, other_lab, person, runs  # noqa: F401
from test_lab_plaza_caparra import GOOD

SURE = {"sure": "1"}
NOT_A_TEST = "THIS LINE IS NOT A TEST........ ???"


def shown(page: str) -> str:
    """The words of a page, without its tags, as a person reads them."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def group(page: str, name: str) -> str:
    """One group of "Needs attention": from its heading to the next one."""
    heading = re.search(rf"<h4>[^<]*{re.escape(name)}[^<]*</h4>.*?(?=<h4>|</section>)", page, re.DOTALL)
    return shown(heading[0]) if heading else ""


def section(page: str, number: int) -> str:
    return shown(re.search(rf'<section aria-labelledby="results-{number}">.*?</section>', page, re.DOTALL)[0])


@pytest.fixture
def files(make_pdf, lab, other_lab):
    """(name, content) of one of each: templates, the model, a scan, a damaged
    file, a repeat, another patient and two files with one name."""
    return [("1.pdf", lab), ("2.pdf", make_pdf("knee.pdf", aiic_page(KNEE)).read_bytes()), ("3.pdf", other_lab),
            ("4.pdf", make_pdf("scan.pdf", scanned_page()).read_bytes()), ("5.pdf", b"%PDF-1.4 broken"), ("6.pdf", lab),
            ("1.pdf", make_pdf("x.pdf", lab_page(title="OTRO LABORATORIO")).read_bytes())]


def send_all(person, files):
    for name, content in files:
        assert person.send(name, content).status_code == 204


# --- test 1: the docket is the command's ---

@pytest.mark.parametrize("fake, model", [
    ({}, "test-model"),
    ({"replies": [dict(CLASSIFY_LAB, patient_name="NADIE")], "lab_replies": ["nonsense", "nonsense"]}, "test-model"),
    ({"replies": [dict(CLASSIFY_LAB, doc_type="other")]}, "test-model"),
    ({"down": True}, "test-model"),
    ({"models": ["another"]}, "test-model"),
    ({}, None),
])
@pytest.mark.parametrize("options", [{}, {"findings": "on", "visit_date": "2031-03-10"}])
def test_the_docket_saved_is_the_one_of_the_command(runs, files, clock, tmp_path, fake, model, options):
    person = Gui(runs, FakeModel(**fake), name=model).browser()
    send_all(person, files)
    person.post(f"/files/{person.number('5.pdf')}/up")  # an order of the user's own
    run = person.read_all(**options)
    assert run.stage == REVIEW
    paths = []
    for d in run.documents:  # the same files for the command, in the same order
        path = tmp_path / "sources" / str(d["position"]) / d["name"]
        path.parent.mkdir(parents=True)
        path.write_bytes(run.copy_of(d).read_bytes())
        paths.append(str(path))
    out = tmp_path / "d.md"
    cli.main([*paths, "-o", str(out), *(["--findings", "--visit-date", "2031-03-10"] if options else [])],
             now=datetime.datetime.fromtimestamp(clock.now), http=FakeModel(**fake).client(), resolve=local_resolver,
             environ={"PEPA_DOCKET_ENDPOINT": "http://192.168.10.5:7999/v1",
                      **({"PEPA_DOCKET_MODEL": model} if model else {})})
    assert person.post("/save").status_code == 200
    answer = person.get("/docket")
    assert answer.data == out.read_bytes() and answer.content_type == "text/markdown; charset=utf-8"
    name = "visit-docket-2031-03-10.md" if options else "visit-docket.md"
    assert answer.headers["Content-Disposition"] == f'attachment; filename="{name}"'
    assert answer.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("options", [{}, {"findings": "on"}])
def test_review_shows_everything_that_the_docket_says(person, files, options):
    send_all(person, files)
    run = person.read_all(**options)
    page, docket = shown(person.get("/").text), run.state["docket"]
    body = docket[:docket.index("\n---\n")]
    cells = [c.strip() for line in body.splitlines() if line.startswith("| ") for c in line.strip("| ").split(" | ")]
    quotes = [line[2:] for line in body.splitlines() if line.startswith("> ")]
    bullets = [line.partition(": ")[2] for line in body[body.index("## Documents"):].splitlines() if line.startswith("- ")]
    assert len(cells) > 80 and len(quotes) > 4 and bullets
    for text in (*cells, *quotes, *bullets):
        text = re.sub(r"\\(.)", r"\1", text)
        text = re.sub(r"^(.*) \(document (\d+)\)$", r"\2. \1", text)  # the GUI says the number first
        if text not in ("File", "---"):  # a file is a "source" in the GUI
            assert text in page, text
    assert ("It measures <3 mm." in page) == bool(options)
    assert ("not reprinted here" in page) != bool(options)


# --- test 2: HTML in a name or in a source ---

class Tags(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.tags, self.attributes = set(), set()
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.attributes |= {k for k, _ in attrs}


def test_html_in_a_source_is_only_text(runs, make_pdf):
    bad = "<script>alert(1)</script>"
    row = (bad, "<b>7</b>", "mg/dL", "<i>1</i>-9", "")
    fake = FakeModel(default=dict(CLASSIFY_LAB, patient_name="PERSONA DE PRUEBA", source_name=f"LAB {bad}"),
                     lab_default={"rows": [dict(test_name=bad, value="<b>7</b>", unit="mg/dL",
                                                reference_range="<i>1</i>-9", flag=None),
                                           dict(test_name="<img src=x onerror=alert(2)>", value="1", unit=None,
                                                reference_range=None, flag=None)]})
    person = Gui(runs, fake).browser()
    person.send(HTML, make_pdf("x.pdf", lab_page(title=f"LAB {bad}", rows=[row])).read_bytes())
    knee = [p.replace("1. Nothing here is real.", f"1. {bad} {{{{7*7}}}}") for p in KNEE]
    person.send("knee<br>.pdf", make_pdf("y.pdf", aiic_page(knee)).read_bytes())
    person.read_all()
    review = person.get("/").text
    assert review.count(html.escape(bad)) >= 2 and "{{7*7}}" in review and "49" not in shown(review)
    assert "&lt;img src=x onerror=alert(2)&gt;" in review  # under Rejected
    for page in (review, person.get("/save").text, person.post("/save").text, person.post("/finish").text,
                 person.post("/change").text, person.get("/review").text, person.get("/screen").text):
        found = Tags(page)
        assert not found.tags & {"img", "b", "i"} and not {a for a in found.attributes if a.startswith("on")}
        assert bad not in page and "knee<br>" not in page
    assert review.count("<script") == 2  # the page's own


# --- test 8: every code in its group, and every state ---

def made_up(position, code):
    """A document with this status, as the database gives it."""
    details = {"reason": reason("file_damaged"), "kind": "ValueError", "document": 1, "name": "one.pdf"}
    return dict(status=status(code, **details), patient=NOT_READ, service_date=NOT_READ, origin=NOT_READ,
                page_count="1", template="", outline=None, items=[], rejected=[])


def test_every_status_has_a_group_or_is_only_in_the_list():
    assert set(GROUPS) == set(STATUSES) - {"not_in_v1"} and set(GROUPS.values()) <= set(ORDER)


@pytest.mark.parametrize("code, name, said", [
    ("not_opened", "another run may read it", "Run again"),
    ("needs_model", "another run may read it", "Run again"),
    ("template_error", "another run may read it", "Run again"),
    ("template_refused", "known lab or clinic", ""),
    ("model_output_invalid", "could not be copied", ""),
    ("copy_mismatch", "could not be copied", ""),
    ("scan_no_text", "is a scan", "the originals"),
    ("scan_hidden_text", "is a scan", "the originals"),
    ("same_file", "more than once", ""),
    ("not_in_v1", None, ""),
])
def test_each_status_is_in_its_group(person, runs, code, name, said):
    person.send("1.pdf")
    run = person.run
    person.read()
    run.start_reading()
    assert run.end(runs.clock(), None, "a docket", documents=[made_up(1, code)])
    page = person.get("/").text
    if name is None:
        assert "Needs attention" not in page
    else:
        assert "1. 1.pdf" in group(page, name) and said in group(page, name) and page.count("<h4>") == 1
    words = person.gui.app.jinja_env.globals["t"].status(run.documents[0]["status"])
    assert words in shown(page) and "No document was transcribed" in page


def test_needs_attention_comes_first_and_says_what_it_found(person, files):
    send_all(person, files)
    person.read_all()
    page = person.get("/").text
    places = [page.index(f'id="{p}"') for p in ("attention", "documents", "results-1", "results-2", "rejected")]
    assert places == sorted(places)
    assert "6. 5.pdf" in group(page, "was not read") and "Run again" in group(page, "was not read")
    patients = group(page, "More than one patient").replace(" :", ":").replace(" ,", ",")
    assert person.names == ["1.pdf", "1.pdf", "2.pdf", "3.pdf", "4.pdf", "5.pdf", "6.pdf"]
    assert "DOE, INVENTED A.: 1. 1.pdf" in patients and "PERSONA DE PRUEBA: 2. 1.pdf, 4. 3.pdf" in patients
    assert "5. 4.pdf" in group(page, "is a scan") and "Use the original" in group(page, "is a scan")
    assert "7. 6.pdf" in group(page, "more than once")
    targets = set(re.findall(r'id="([^"]+)"', page))
    assert {a for a in re.findall(r'href="#([^"]+)"', page)} <= targets  # every link has its place


def test_nothing_to_attend_to(person, lab):
    person.send("1.pdf", lab)
    person.read_all()
    page = person.get("/").text
    assert "Needs attention" not in page and "Rejected None." in shown(page) and "Run again" not in page
    assert "not interpreted" in page.lower() and "Check every value against the original" in page


def test_items_not_read_are_announced_three_times(person, make_pdf):
    person.send("1.pdf", make_pdf("x.pdf", caparra_page([GOOD, NOT_A_TEST])).read_bytes())
    run = person.read_all()
    assert run.documents[0]["status"]["details"]["items"] == 1
    page = person.get("/").text
    assert "1. 1.pdf : 1 item" in group(page, "not read")
    assert "Not complete: 1 item was not read. See page 1 of the original." in section(page, 1)
    assert "Rejected (1)" in page and NOT_A_TEST.split(".")[0] in shown(page)


def test_the_notes_of_the_lab_come_before_the_rows(person, make_pdf):
    person.send("1.pdf", make_pdf("x.pdf", caparra_page([GOOD, "SPECIMEN HEMOLYZED"])).read_bytes())
    person.read_all()
    text = section(person.get("/").text, 1)
    assert "Also printed by the lab, word for word: Page 1, " in text and ": SPECIMEN HEMOLYZED" in text
    assert text.index("SPECIMEN HEMOLYZED") < text.index("Value Unit")


def test_findings_that_were_not_asked_for_are_not_kept(person, make_pdf):
    person.send("1.pdf", make_pdf("x.pdf", aiic_page(KNEE)).read_bytes())
    for options, kept in (({}, False), ({"findings": "on"}, True)):
        person.read_all(**options)
        with person.run.database() as db:
            fields = " ".join(row[0] for row in db.execute("select fields from item"))
        assert ("It measures" in fields) == kept and "Nothing here is real" in fields
        person.post("/change", data=SURE)


def test_reading_again_leaves_nothing_of_the_first_time(person, make_pdf):
    person.send("1.pdf", make_pdf("x.pdf", caparra_page([GOOD, NOT_A_TEST])).read_bytes())
    for _ in range(2):
        person.read_all()
        page = person.get("/").text
        assert "Rejected (1)" in page and page.count('class="copied" translate="no">HEMOGLOBIN<') == 1


def test_the_lab_graphic_is_explained_only_for_that_lab(person, lab, other_lab):
    person.send("1.pdf", lab)
    person.send("2.pdf", other_lab)
    person.read_all()
    page = person.get("/").text
    assert "graphic of brackets" in section(page, 1) and "Read by the template lab-plaza-caparra" in section(page, 1)
    assert "graphic of brackets" not in section(page, 2)
    assert "Read by the model fake-model-1: check each value against the original." in section(page, 2)


def test_the_same_results_in_two_files(person, make_pdf, lab):
    person.send("1.pdf", lab)
    person.send("2.pdf", make_pdf("x.pdf", caparra_page([GOOD])).read_bytes() + b"\n% another copy\n")
    person.read_all()
    page = person.get("/").text
    assert "2. 2.pdf" in group(page, "same results") and "The same results as document 1 (1.pdf)." in section(page, 2)


def test_no_results_and_every_row_rejected(runs, other_lab):
    wrong = {"rows": [dict(test_name="NOT THERE", value="1", unit=None, reference_range=None, flag=None)]}
    fake = FakeModel(lab_replies=[{"rows": []}, wrong])
    person = Gui(runs, fake).browser()
    person.send("1.pdf", other_lab)
    person.send("2.pdf", other_lab + b"\n% 2\n")
    person.read_all()
    page = person.get("/").text
    for number in (1, 2):
        text = section(page, number)
        items = person.run.documents[number - 1]["status"]["details"]["items"]
        assert ("No test results could be read." if items else "No test results found.") in text
        assert not items or ("Not complete" in text and "See Rejected" in text)
    assert person.run.documents[1]["status"]["details"]["items"]


def test_empty_cells_are_not_mistaken_for_printed_ones(runs, make_pdf):
    row = dict(test_name="Glucosa", value="104", unit=None, reference_range=None, flag=None)
    person = Gui(runs, FakeModel(lab_default={"rows": [row]})).browser()
    person.send("1.pdf", make_pdf("x.pdf", lab_page(rows=[("Glucosa", "104", "", "", "")])).read_bytes())
    person.read_all()
    page = person.get("/").text
    assert section(page, 1).endswith(f"Glucosa 104 {NOT_PRINTED} {NOT_PRINTED} {NONE_PRINTED} 1 Not checked Compare Glucosa Back to the documents")
    assert f"<em>{NONE_PRINTED}</em>" in page


@pytest.mark.parametrize("content, options, said", [
    (b"%PDF-1.4 broken", {}, "None of the sources could be opened."),
    (None, {"name": None}, "no model name"),
    (None, {"fake": FakeModel(down=True)}, "model"),
    (None, {"fake": FakeModel(models=["another"])}, "model"),
])
def test_when_there_is_no_docket(runs, other_lab, content, options, said):
    person = Gui(runs, **options).browser()
    person.send("1.pdf", content or other_lab)
    run = person.read_all()
    page = person.get("/").text
    assert run.state["problem"] and not run.state["docket"] and said in page and "There is no docket to save" in page
    assert page.count("Run again") == 1 and "Go to Save" not in page and "Change the sources" in page
    assert person.get("/docket").status_code == 404
    for answer in (person.get("/save", HX_Request="true"), person.post("/save", HX_Request="true")):
        assert answer.status_code == 422 and "There is no docket to save" in answer.text
    assert not person.run.state["saved"]


def test_only_scans(person, make_pdf):
    for n in (1, 2):
        person.send(f"{n}.pdf", make_pdf(f"{n}.pdf", *[scanned_page()] * n).read_bytes())
    person.read_all()
    page = person.get("/").text
    assert "None of the documents could be read" in group(page, "2 documents are scans") and "Go to Save" in page
    assert person.get("/docket").status_code == 200


def test_the_model_is_lost_halfway(runs, other_lab, lab):
    fake = FakeModel()
    person = Gui(runs, fake).browser()
    person.send("1.pdf", lab)
    person.send("2.pdf", other_lab)
    fake.down = True
    person.read_all()
    page = person.get("/").text
    assert "2. 2.pdf" in group(page, "was not read") and "Read by the template" in section(page, 1)
    assert "not finished: 1 document was not read" in person.get("/save").text
    fake.down = False
    person.read_all()  # "Run again"
    page = person.get("/").text
    assert "was not read, and another" not in page and "Read by the model" in section(page, 2)
    assert "not finished" not in person.get("/save").text


def test_attention_keeps_its_order():
    documents = [dict(position=n, status={"code": c, "details": {}}) for n, c in enumerate(reversed(GROUPS), 1)]
    documents += [dict(position=20, status={"code": TRANSCRIBED, "details": transcribed(1, [1], 0, 1, "x").details}),
                  dict(position=21, status=None)]
    assert [g["name"] for g in attention(documents, [("A", [1]), ("B", [2, 20])])] == list(ORDER)


# --- Save ---

def test_save_says_only_that_the_button_was_pressed(person, lab, runs):
    person.send("1.pdf", lab)
    person.read_all(visit_date="2031-03-10")
    page = person.get("/save").text
    assert "visit-docket-2031-03-10.md" in page and "was pressed" not in page and not person.run.state["saved"]
    answer = person.post("/save", HX_Request="true")
    assert answer.headers["HX-Trigger"] == "docket-ready" and "was pressed" in answer.text
    assert "was pressed" in person.get("/save").text and person.run.state["saved"]
    first = person.get("/docket").data
    assert person.get("/docket").data == first and person.run.stage == REVIEW  # saving deletes nothing


def test_what_is_opened_after_the_reading_is_use(person, lab, clock):
    person.send("1.pdf", lab)
    person.read_all()
    for path in ("/save", "/review"):
        clock.now += IDLE - 1
        assert person.get(path).status_code == 200
    assert "The reading ended" not in person.get("/review").text  # said once, when it ends
    clock.now += IDLE - 1
    assert "The reading ended" in person.get("/screen").text  # the page by itself: not use
    clock.now += 1
    for answer in (person.get("/save"), person.get("/review"), person.get("/docket"), person.post("/save"),
                   person.post("/change")):
        assert answer.status_code == 404


def test_results_are_only_for_the_browser_with_the_key(person, made, lab):
    person.send("1.pdf", lab)
    person.read_all()
    other = made.browser()
    for answer in (other.get("/review"), other.get("/save"), other.get("/docket"), other.post("/save"),
                   other.post("/change", data=SURE), other.post("/finish", data=SURE)):
        assert answer.status_code == 404 and "HEMOGLOBIN" not in answer.text
    assert person.run.stage == REVIEW and not person.run.state["saved"]


# --- test 17: Finish asks first ---

def test_finish_asks_first_when_the_docket_was_not_saved(person, lab, tmp_path):
    person.send("1.pdf", lab)
    person.read_all()
    answer = person.post("/finish")
    assert answer.headers["HX-Retarget"] == "#ask" and "has not been pressed in this run" in html.unescape(answer.text)
    assert "HX-Refresh" not in answer.headers and person.run.stage == REVIEW and person.run.state["docket"]
    assert person.post("/finish", data=SURE).headers["HX-Refresh"] == "true" and files_left(tmp_path) == ["lock"]


def test_finish_does_not_ask_when_it_was_saved(person, lab, tmp_path):
    person.send("1.pdf", lab)
    person.read_all()
    person.post("/save")
    assert person.post("/finish").headers["HX-Refresh"] == "true" and files_left(tmp_path) == ["lock"]


def test_a_new_reading_has_not_been_saved(person, lab):
    person.send("1.pdf", lab)
    person.read_all()
    person.post("/save")
    person.read_all()
    assert not person.run.state["saved"] and person.post("/finish").headers["HX-Retarget"] == "#ask"


# --- test 20: an open page goes back to Choose ---

@pytest.mark.parametrize("path", ["/time", "/screen", "/review", "/save"])
def test_an_open_page_goes_back_when_its_run_is_deleted(person, lab, runs, path):
    person.send("1.pdf", lab)
    person.read_all()
    runs.delete(person.run)
    answer = person.get(path, HX_Request="true")
    assert answer.status_code == 404 and answer.headers["HX-Refresh"] == "true" and "HEMOGLOBIN" not in answer.text
    page = person.get("/").text
    assert "no run to show" in page and "Add a source first" in page


# --- "Change the sources" ---

def test_change_the_sources_keeps_them_and_drops_what_was_read(person, lab, other_lab):
    for name in ("1.pdf", "2.pdf"):
        person.send(name, lab if name == "1.pdf" else other_lab)
    person.post(f"/files/{person.number('2.pdf')}/up")
    person.read_all(visit_date="2031-03-10", findings="on")
    answer = person.post("/change")
    assert answer.headers["HX-Retarget"] == "#ask" and "the sources stay" in answer.text
    assert person.run.stage == REVIEW and person.run.state["docket"]  # only asked
    page = person.post("/change", data=SURE).text
    run = person.run
    assert run.stage == CHOOSING and run.state["docket"] is None and person.names == ["2.pdf", "1.pdf"]
    assert 'value="2031-03-10"' in page and "checked" in page and "HEMOGLOBIN" not in page
    with run.database() as db:
        assert not db.execute("select * from item").fetchall() and not db.execute("select * from rejected").fetchall()
        assert db.execute("select patient, outline from document where patient not null or outline not null").fetchone() is None
    person.send("3.pdf", lab + b"\n% 3\n")
    person.post(f"/files/{person.number('2.pdf')}/remove")
    person.read_all()
    assert [d["status"]["code"] for d in person.run.documents] == [TRANSCRIBED] * 2 and person.names == ["1.pdf", "3.pdf"]


def test_change_the_sources_does_not_ask_when_nothing_would_be_lost(person, lab):
    person.send("1.pdf", lab)
    person.read_all()
    person.post("/save")
    person.post("/change")
    assert person.run.stage == CHOOSING and not person.run.state["saved"]
    person.post(f"/files/{person.number('1.pdf')}/remove")
    person.send("2.pdf")
    person.read_all()
    assert person.run.state["problem"]  # no docket either
    person.post("/change")
    assert person.run.stage == CHOOSING and person.run.state["problem"] is None


def test_the_sources_cannot_be_changed_while_they_wait(person, lab):
    person.send("1.pdf", lab)
    person.read()
    assert person.post("/change").status_code == 422 and person.run.stage == WAITING
