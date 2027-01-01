"""Compare and the marks: an item beside the page it was copied from. Invented
files and a fake model only."""
import html
import io
import re
import threading

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from aiic_pages import KNEE, aiic_page
from caparra_pages import caparra_page
from conftest import CLASSIFY_LAB, FakeModel, lab_page
from md_visit_docket.gui import app as gui
from md_visit_docket.gui.app import SIZES
from md_visit_docket.gui.runs import CHOOSING, IDLE, REVIEW
from md_visit_docket.pdftext import draw_page
from test_gui_reading import HTML, Gui, clock, files_left, lab, made, other_lab, person, runs, slow, until  # noqa: F401
from test_gui_review import SURE, Tags, shown
from test_lab_plaza_caparra import GOOD


@pytest.fixture
def two_pages(make_pdf):
    """It needs the model. Three rows on each page, so seven items with the heading."""
    return make_pdf("two.pdf", lab_page(), lab_page(title="SECOND PAGE")).read_bytes()


@pytest.fixture
def read(person, two_pages):
    """A person whose document of two pages was read."""
    person.send("two.pdf", two_pages)
    person.read_all()
    return person


def items(person):
    documents = person.run.documents
    person.run.add_results(documents)
    return [item for d in documents for item in d["copied"]]


def picture(answer):
    assert answer.status_code == 200 and answer.content_type == "image/png"
    return Image.open(io.BytesIO(answer.data)).convert("L")


def ink(image, *box):
    """How many dark points there are in this part of a picture, given in points of
    a Letter page, from its top left."""
    scale = image.width / 612
    return sum(image.crop(tuple(int(x * scale) for x in box)).histogram()[:100])


def pressed(page):
    return re.findall(r'id="([a-z0-9-]+)" aria-pressed="true"', page)


def source_shown(page):
    return re.search(r'<img src="([^"]+)"', page)[1]


# --- drawing a page ---

@pytest.mark.parametrize("size, pixels", SIZES.items())
def test_the_picture_of_a_page_has_the_size_of_its_limit(read, size, pixels):
    drawn = picture(read.get(f"/picture/1/2/{size}"))
    assert max(drawn.size) == pixels <= 3000 and min(drawn.size) == pytest.approx(pixels * 612 / 792, abs=1)
    assert ink(drawn, 72, 120, 540, 200) > 50  # the rows are there


def test_a_page_on_its_side_is_drawn_as_it_is_read(make_pdf, tmp_path):
    writer = PdfWriter()
    writer.add_page(PdfReader(make_pdf("x.pdf")).pages[0]).rotate(90)
    writer.write(tmp_path / "turned.pdf")
    upright, turned = (draw_page(tmp_path / name, 1, 800).convert("L") for name in ("x.pdf", "turned.pdf"))
    assert upright.size == turned.size[::-1] == (618, 800)
    assert abs(sum(upright.histogram()[:100]) - sum(turned.histogram()[:100])) < 300  # all of it is there


def test_what_was_typed_in_a_form_is_drawn(make_pdf):
    """The library leaves it out unless told, and the user would not see it."""
    def form(value):
        def draw(pdf):
            pdf.acroForm.textfield(name="a", value=value, x=72, y=600, width=200, height=30, borderWidth=0)
        return draw
    full, empty = (ink(draw_page(make_pdf(f"{n}.pdf", form(v)), 1, 1500).convert("L"), 76, 164, 268, 190)
                   for n, v in enumerate(("104 INVENTED", "")))
    assert full > empty + 100


def test_a_picture_is_of_the_page_asked_for(person, make_pdf):
    def mark(y):
        def draw(pdf):
            lab_page()(pdf)
            pdf.rect(300, y, 50, 50, fill=1)
        return draw
    person.send("1.pdf", make_pdf("x.pdf", mark(100), mark(300)).read_bytes())
    person.send("2.pdf", make_pdf("y.pdf", mark(200)).read_bytes())
    person.read_all()
    for address, y in (("1/1", 100), ("1/2", 300), ("2/1", 200)):
        drawn = picture(person.get(f"/picture/{address}/fit"))
        assert [ink(drawn, 300, 742 - at, 350, 792 - at) > 1000 for at in (100, 200, 300)] == [at == y for at in (100, 200, 300)]


@pytest.mark.parametrize("address", ["1/0/fit", "1/3/fit", "2/1/fit", "0/1/fit", "1/1/400", "1/1/", "1/1/..", "x/1/fit", "1/-1/fit"])
def test_there_is_no_other_picture(read, address):
    assert read.get(f"/picture/{address}").status_code == 404


def test_a_page_is_kept_nowhere(read, tmp_path):
    before = {p: p.stat().st_size for p in tmp_path.rglob("*")}
    answer = read.get("/picture/1/1/200")
    assert answer.headers["Cache-Control"] == "no-store" and "ETag" not in answer.headers
    assert answer.headers["X-Content-Type-Options"] == "nosniff"
    assert {p: p.stat().st_size for p in tmp_path.rglob("*")} == before


def test_a_page_that_cannot_be_drawn(read, monkeypatch, capsys):
    def fails(*_):
        raise ValueError("PRIVATE NAME")
    monkeypatch.setattr(gui, "draw_page", fails)
    answer = read.get("/picture/1/1/fit")
    assert answer.status_code == 500 and "PRIVATE" not in answer.text
    assert capsys.readouterr().err == "md-visit-docket-gui: error: ValueError\n" and not read.gui.worker.pdf.locked()


# --- test 5: only with the key ---

def test_without_the_key_there_is_nothing_to_compare(read, made, runs):
    number = items(read)[0]["id"]
    stranger, wrong = made.browser(), made.browser()
    wrong.send("other.pdf")  # a run of their own
    for browser, code in ((stranger, 404), (wrong, 404)):
        answers = [browser.get("/picture/1/1/fit"), browser.get(f"/review?item={number}")]
        if browser is stranger:
            answers += [browser.get(f"/compare/{number}"), browser.post(f"/compare/{number}/matches")]
            assert all(a.headers["HX-Refresh"] == "true" for a in answers)
            assert all(a.status_code == code for a in answers)
        else:
            assert answers[0].status_code == code
            assert browser.get(f"/compare/{number}").status_code == browser.post(f"/compare/{number}/matches").status_code == 422
        assert all("Glucosa" not in a.text for a in answers)
    assert not read.run.marks()
    assert read.post(f"/compare/{number}/matches", origin="http://evil.example").status_code == 403 and not read.run.marks()


def test_a_deleted_run_has_no_pictures(read, runs):
    number = items(read)[0]["id"]
    runs.delete(read.run)
    for answer in (read.get("/picture/1/1/fit"), read.get(f"/compare/{number}"), read.post(f"/compare/{number}/matches")):
        assert answer.status_code == 404 and answer.headers["HX-Refresh"] == "true"


# --- test 12: a page is drawn while the model answers ---

def test_a_page_is_drawn_while_the_model_answers_another_run(slow, lab, other_lab):
    slow.fake.go_on.clear()
    first, second = slow.browser(), slow.browser()
    first.send("1.pdf", lab)
    first.read()
    until(lambda: first.run.stage == REVIEW)
    second.send("2.pdf", other_lab)
    second.read()
    assert slow.fake.asked.wait(10)  # and it does not answer yet
    picture(first.get("/picture/1/1/fit"))
    assert second.run.stage != REVIEW
    slow.fake.go_on.set()
    until(lambda: second.run.stage == REVIEW)


def test_a_page_is_drawn_only_with_the_lock(read, monkeypatch):
    real, held, lock = gui.draw_page, [], read.gui.worker.pdf
    monkeypatch.setattr(gui, "draw_page", lambda *a: (held.append(lock.locked()), real(*a))[1])
    lock.acquire()
    got = []
    waits = threading.Thread(target=lambda: got.append(read.get("/picture/1/1/fit").status_code))
    waits.start()
    waits.join(0.3)
    assert waits.is_alive() and not held
    lock.release()
    waits.join(10)
    assert got == [200] and held == [True] and not lock.locked()


# --- Compare ---

def test_every_item_can_be_compared_with_its_own_page(read):
    found = items(read)
    assert [(i["kind"], i["page"]) for i in found] == [("heading", 1)] + [("row", 1)] * 3 + [("row", 2)] * 3
    review = read.get("/").text
    for place, item in enumerate(found, 1):
        assert review.count(f'hx-get="/compare/{item["id"]}"') == 1
        page = read.get(f"/compare/{item['id']}").text
        words = shown(page)
        assert source_shown(page) == f"/picture/1/{item['page']}/fit" and f"Page {item['page']} of 2" in words
        assert f"Item {place} of 7" in words and "1. two.pdf" in words and "Is this copied as printed?" in words
        for value in item["fields"].values():
            assert (value or "(no") in words
        assert ('id="item-before" disabled' in page) == (place == 1) and ('id="item-after" disabled' in page) == (place == 7)
        if place > 1:
            assert f'id="item-before" hx-get="/compare/{found[place - 2]["id"]}?size=fit"' in page
        if place < 7:
            assert f'id="item-after" hx-get="/compare/{found[place]["id"]}?size=fit"' in page


def test_every_kind_of_item_has_its_button(person, make_pdf):
    person.send("1.pdf", make_pdf("x.pdf", caparra_page([GOOD, "SPECIMEN HEMOLYZED"])).read_bytes())
    person.send("2.pdf", make_pdf("y.pdf", aiic_page(KNEE)).read_bytes())
    person.read_all(findings="on")
    found, review = items(person), person.get("/").text
    assert [i["kind"] for i in found] == ["heading", "note", "row", "heading"] + ["section"] * 4
    for item in found:
        assert review.count(f'id="item-{item["id"]}"') == 1
    words = [shown(person.get(f"/compare/{i['id']}").text) for i in found]
    assert "SPECIMEN HEMOLYZED" in words[1] and "Note by the lab" in words[1]
    assert "INVENTED KNEE SERIES" in words[3] and "Nobody At All, M.D." in words[3]
    assert "(printed as CLINICAL INDICATION)" in words[4] and "Item 2 of 5" in words[4]


def test_what_was_copied_of_a_document_not_transcribed_can_be_compared(runs, other_lab):
    fake = FakeModel(default=dict(CLASSIFY_LAB, doc_type="other"))
    person = Gui(runs, fake).browser()
    person.send("1.pdf", other_lab)
    person.read_all()
    (item,) = items(person)
    review = person.get("/").text
    assert item["kind"] == "heading" and f'hx-get="/compare/{item["id"]}"' in review and "0 of 1 checked" in review
    assert "PERSONA DE PRUEBA" in person.get(f"/compare/{item['id']}").text


def test_looking_at_another_page_and_size(read):
    first, last = items(read)[0]["id"], items(read)[-1]["id"]
    page = read.get(f"/compare/{first}?page=2&size=200").text
    assert source_shown(page) == "/picture/1/2/200" and "not the page of the item, which is page 1" in page
    assert pressed(page)[0] == "size-200" and 'class="frame size-200"' in page
    assert f'id="page-own" hx-get="/compare/{first}?size=200"' in page and 'id="page-after" disabled' in page
    page = read.get(f"/compare/{last}?size=150").text  # the size stays, and the page is the item's
    assert source_shown(page) == "/picture/1/2/150" and "not the page of the item" not in page
    for wrong in ("?page=3", "?page=-1", "?size=400", "?size=%3Cb%3E"):
        assert read.get(f"/compare/{first}{wrong}").status_code == 404


def test_a_document_of_one_page_offers_no_other(person, lab):
    person.send("1.pdf", lab)
    person.read_all()
    page = person.get(f"/compare/{items(person)[0]['id']}").text
    assert "Page 1 of 1" in page and "page-before" not in page


def test_html_is_only_text_in_compare(runs, make_pdf):
    bad = "<script>alert(1)</script>"
    row = dict(test_name=bad, value="<b>7</b>", unit="mg/dL", reference_range=None, flag=None)
    person = Gui(runs, FakeModel(lab_default={"rows": [row]})).browser()
    person.send(HTML, make_pdf("x.pdf", lab_page(rows=[(bad, "<b>7</b>", "mg/dL", "", "")])).read_bytes())
    person.read_all()
    number = items(person)[1]["id"]
    for page in (person.get(f"/compare/{number}").text, person.post(f"/compare/{number}/differs").text,
                 person.get("/review").text, person.get("/save").text):
        found = Tags(page)
        assert html.escape(bad) in page and bad not in page and "b" not in found.tags and "<img src=x" not in page
        assert not {a for a in found.attributes if a.startswith("on")} and 'src=x onerror="' not in page


def test_html_in_a_note_or_a_reading_is_only_text_in_compare(person, make_pdf):
    knee = [p.replace("1. Nothing here is real.", "1. Nothing <b>here</b> is real.") for p in KNEE]
    person.send("1.pdf", make_pdf("x.pdf", caparra_page([GOOD, "SPECIMEN <b>HEMOLYZED</b>"])).read_bytes())
    person.send("2.pdf", make_pdf("y.pdf", aiic_page(knee)).read_bytes())
    person.read_all()
    pages = [person.get(f"/compare/{i['id']}").text for i in items(person)]
    assert sum("&lt;b&gt;HEMOLYZED" in p for p in pages) == sum("&lt;b&gt;here" in p for p in pages) == 1
    assert not any("b" in Tags(p).tags for p in pages)


def test_going_back_leads_to_the_item(read):
    number = items(read)[3]["id"]
    assert f'hx-get="/review?item={number}"' in read.get(f"/compare/{number}").text
    page = read.get(f"/review?item={number}").text
    assert page.count("data-return") == 1 and re.search(rf'id="item-{number}"[^>]* data-return>', page)
    assert "data-return" not in read.get("/review").text + read.get("/review?item=x").text + read.get("/").text


def test_comparing_is_use(read, clock):
    number = items(read)[0]["id"]
    for ask in (lambda: read.get(f"/compare/{number}"), lambda: read.post(f"/compare/{number}/matches"),
                lambda: read.get(f"/review?item={number}")):
        clock.now += IDLE - 1
        assert ask().status_code == 200


# --- test 15: marks ---

def test_marking_changing_and_removing(read):
    docket, numbers = read.run.state["docket"], [i["id"] for i in items(read)]
    said = lambda: shown(read.get("/").text)  # noqa: E731
    before = [(i["id"], i["fields"], i["page"]) for i in items(read)]
    assert "0 of 7 checked." in said() and "not match" not in said()
    page = read.post(f"/compare/{numbers[1]}/matches", data={"page": "2", "size": "150"}).text
    assert pressed(page) == ["size-150", "mark-matches"] and source_shown(page) == "/picture/1/2/150"  # nothing else moves
    assert "1 of 7 checked." in shown(page) and "1 of 7 checked." in said()
    page = read.post(f"/compare/{numbers[1]}/differs").text
    assert pressed(page) == ["size-fit", "mark-differs"] and "1 of 7 checked, 1 does not match." in said()
    read.post(f"/compare/{numbers[2]}/differs")
    read.post(f"/compare/{numbers[3]}/matches")
    assert "3 of 7 checked, 2 do not match." in said()
    assert [i["mark"] for i in items(read)] == [None, "differs", "differs", "matches", None, None, None]
    page = read.post(f"/compare/{numbers[1]}/none").text
    assert pressed(page) == ["size-fit", "mark-none"] and "2 of 7 checked, 1 does not match." in said()
    assert read.run.state["docket"] == docket and read.get("/docket").data == docket.encode()
    assert [(i["id"], i["fields"], i["page"]) for i in items(read)] == before


def test_there_is_no_other_mark(read):
    number = items(read)[0]["id"]
    for path, code in ((f"/compare/{number}/high", 404), (f"/compare/{number}/", 404), ("/compare/999/matches", 422)):
        assert read.post(path).status_code == code
    assert not read.run.marks()


def test_an_old_page_cannot_mark_another_item(read, two_pages):
    """After the documents are read again, the numbers of the items are new."""
    old = {i["id"] for i in items(read)}
    read.read_all()
    assert not old & {i["id"] for i in items(read)}
    for number in old:
        answer = read.post(f"/compare/{number}/matches", HX_Request="true")
        assert answer.status_code == 422 and "not there any more" in answer.text and answer.headers["HX-Retarget"] == "#problem"
        assert read.get(f"/compare/{number}").status_code == 422
    assert not read.run.marks()


def test_reading_again_asks_first_only_when_there_are_marks(read):
    number = items(read)[0]["id"]
    read.post(f"/compare/{number}/matches")
    answer = read.post("/read")
    assert answer.headers["HX-Retarget"] == "#ask" and "1 mark will be lost." in answer.text and "Run again" in answer.text
    assert "Save docket" not in answer.text and read.run.stage == REVIEW and read.run.marks() == 1
    read.read_all(**SURE)
    assert read.run.stage == REVIEW and not read.run.marks()
    assert "HX-Retarget" not in read.read().headers


def test_changing_the_sources_asks_first_when_there_are_marks(read):
    read.post("/save")
    for number in [i["id"] for i in items(read)][:2]:
        read.post(f"/compare/{number}/matches")
    answer = read.post("/change")
    assert "2 marks will be lost." in answer.text and "has not been pressed" not in answer.text and read.run.marks() == 2
    read.post("/change", data=SURE)
    assert read.run.stage == CHOOSING and not read.run.marks()
    assert read.get("/picture/1/1/fit").status_code == 404


# --- test 16: saving with an item that does not match ---

def test_save_names_what_does_not_match(read):
    numbers = [i["id"] for i in items(read)]
    page = read.get("/save").text
    assert "0 of 7 checked." in shown(page) and "does not match" not in page
    for place, mark in ((0, "differs"), (1, "matches"), (5, "differs")):
        read.post(f"/compare/{numbers[place]}/{mark}")
    page = read.get("/save").text
    words = shown(page)
    assert "3 of 7 checked, 2 do not match." in words and "the docket will still contain them:" in words
    assert "1. two.pdf, page 1: Patient, date and other details" in words and "1. two.pdf, page 2: Creatinina" in words
    assert words.count("two.pdf, page") == 2 and page.index('id="wrong"') < page.index('hx-post="/save"')
    assert f'hx-get="/compare/{numbers[5]}"' in page
    docket = read.run.state["docket"]
    assert read.post("/save").status_code == 200 and read.get("/docket").data == docket.encode()
    assert "not match" not in docket and docket.count("Creatinina") == 2


def test_the_marks_are_deleted_with_the_run(read, tmp_path):
    read.post(f"/compare/{items(read)[0]['id']}/matches")
    read.post("/finish", data=SURE)
    assert files_left(tmp_path) == ["lock"]
