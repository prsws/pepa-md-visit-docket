"""What was added to a page is not in its text: what was typed, chosen or ticked
in the boxes of a form, and notes written on top. It is not read, and the docket
says so. Invented files only."""
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import FreeText, Highlight, Link, Text
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, TextStringObject

from aiic_pages import KNEE, aiic_page
from caparra_pages import caparra_page
from conftest import CLASSIFY_LAB, NO_ROWS, FakeModel, lab_page, scan_with_text, scanned_page
from md_visit_docket.codes import TRANSCRIBED
from md_visit_docket.pdftext import read_pdf
from test_gui_reading import clock, made, person, runs  # noqa: F401
from test_gui_review import shown
from test_lab_plaza_caparra import GOOD
from test_run import command, make

TYPED = "INVENTED 777.7"


def typed(pdf, value=TYPED, name="typed", **more):
    pdf.acroForm.textfield(**{**dict(name=name, value=value, x=72, y=300, width=200, height=20), **more})


def with_form(page, *boxes):
    """A page of the other helpers with these boxes, or with one that was typed in."""
    def draw(pdf):
        page(pdf)
        for box in boxes or (typed,):
            box(pdf)
    return draw


def rows(result, number=1):
    return [(r.page, r.what, str(r.reason)) for r in result.documents[number - 1].rejected if r.what in ("Form boxes", "Added notes")]


def said(count=1, page="1"):
    return (page, "Form boxes", f"{count} filled in and not read: use the original")


# --- what counts as filled ---

@pytest.mark.parametrize("box, filled", [
    (typed, True),
    (lambda pdf: typed(pdf, "Off"), True),
    (lambda pdf: typed(pdf, "one\ntwo", fieldFlags="multiline"), True),
    (lambda pdf: typed(pdf, "\u00c1\u00f1o"), True),
    (lambda pdf: typed(pdf, ""), False),
    (lambda pdf: typed(pdf, "   "), False),
    (lambda pdf: typed(pdf, annotationFlags="hidden"), False),
    (lambda pdf: pdf.acroForm.choice(name="c", value="Two", options=["One", "Two"], x=72, y=300, width=90, height=20), True),
    (lambda pdf: pdf.acroForm.checkbox(name="t", checked=True, x=72, y=300), True),
    (lambda pdf: pdf.acroForm.checkbox(name="t", checked=False, x=72, y=300), False),
    (lambda pdf: pdf.linkURL("http://example.com/", (72, 300, 200, 320)), False),
])
def test_which_boxes_are_filled(make_pdf, box, filled):
    assert read_pdf(make_pdf("x.pdf", with_form(lab_page(), box))).forms == ({1: 1} if filled else {})


def test_one_choice_among_several_counts_once(make_pdf):
    def choices(pdf):
        for n, value in enumerate("abc"):
            pdf.acroForm.radio(name="r", value=value, selected=value == "b", x=72 + 30 * n, y=300)
    assert read_pdf(make_pdf("x.pdf", with_form(lab_page(), choices))).forms == {1: 1}


def test_boxes_are_counted_on_their_own_page(make_pdf):
    two = with_form(lab_page(), lambda pdf: typed(pdf, name="a"), lambda pdf: typed(pdf, name="b", y=200))
    path = make_pdf("x.pdf", with_form(lab_page(), lambda pdf: typed(pdf, name="c")), lab_page(), two)
    assert read_pdf(path).forms == {1: 1, 3: 2}


def _changed(path, change):
    writer = PdfWriter(clone_from=path)
    change(writer)
    writer.write(path)
    return path


def test_a_box_whose_value_is_kept_above_it(make_pdf):
    """A field can be apart from the box that shows it, as with one field in two places."""
    def split(writer):
        box = writer.pages[0]["/Annots"][0].get_object()
        field = writer._add_object(DictionaryObject({
            NameObject("/T"): box.pop("/T"), NameObject("/FT"): box.pop("/FT"), NameObject("/V"): box.pop("/V"),
            NameObject("/Kids"): ArrayObject([list.__getitem__(writer.pages[0]["/Annots"], 0)])}))  # not what it points to
        box[NameObject("/Parent")] = field
        writer._root_object["/AcroForm"][NameObject("/Fields")] = ArrayObject([field])
    path = _changed(make_pdf("x.pdf", with_form(lab_page())), split)
    assert "/V" not in PdfReader(path).pages[0]["/Annots"][0].get_object()
    assert read_pdf(path).forms == {1: 1}


def test_boxes_whose_form_was_taken_away(make_pdf):
    """Some programs leave them, and some viewers still show them."""
    def drop(writer):
        del writer._root_object["/AcroForm"]
    path = _changed(make_pdf("x.pdf", with_form(lab_page(), typed, lambda pdf: typed(pdf, "", "empty", y=200))), drop)
    assert read_pdf(path).forms == {1: 1}


def test_a_signature_is_not_something_typed(make_pdf):
    def sign(writer):
        writer.pages[0]["/Annots"][0].get_object().update({
            NameObject("/FT"): NameObject("/Sig"),
            NameObject("/V"): DictionaryObject({NameObject("/Type"): NameObject("/Sig"), NameObject("/Name"): TextStringObject("NOBODY")})})
    assert read_pdf(_changed(make_pdf("x.pdf", with_form(lab_page())), sign)).forms == {}


def test_an_odd_box_does_not_stop_the_reading(make_pdf):
    def spoil(writer):
        box = writer.pages[0]["/Annots"][0].get_object()
        box[NameObject("/V")] = DictionaryObject({NameObject("/A"): TextStringObject("b")})
        box[NameObject("/FT")] = NameObject("/Nothing")
        writer.pages[0]["/Annots"].append(DictionaryObject())
    doc = read_pdf(_changed(make_pdf("x.pdf", with_form(lab_page())), spoil))
    assert not doc.problem and "Glucosa" in doc.pages[0]


def test_what_is_not_a_box_of_a_form_does_not_count(make_pdf):
    def stamp(writer):
        writer.pages[0]["/Annots"][0].get_object().update(
            {NameObject("/Subtype"): NameObject("/Stamp"), NameObject("/AS"): NameObject("/On")})
    assert read_pdf(_changed(make_pdf("x.pdf", with_form(lab_page())), stamp)).forms == {}


# --- notes on top of a page ---

WHERE = (72, 200, 300, 230)


def highlight(**more):
    corners = ArrayObject(map(FloatObject, (72, 660, 200, 660, 72, 640, 200, 640)))
    return worded(Highlight(rect=(72, 640, 200, 660), quad_points=corners), **more)


def worded(note, words=None, kind=None, flags=None):
    for name, value in (("/Contents", words and TextStringObject(words)), ("/Subtype", kind and NameObject(kind)),
                        ("/F", flags and FloatObject(flags))):
        if value:
            note[NameObject(name)] = value
    return note


def noted(path, *notes, page=0):
    return _changed(path, lambda writer: [writer.add_annotation(page, note) for note in notes])


@pytest.mark.parametrize("note, counts", [
    (lambda: FreeText(text=TYPED, rect=WHERE), True),  # a text tool
    (lambda: Text(text=TYPED, rect=WHERE), True),      # a sticky note
    (lambda: highlight(words=TYPED), True),            # a remark on a highlight
    (lambda: worded(FreeText(text=TYPED, rect=WHERE), kind="/Stamp"), True),
    (lambda: FreeText(text="   ", rect=WHERE), False),
    (lambda: highlight(), False),
    (lambda: worded(Text(text=TYPED, rect=WHERE), flags=2), False),  # hidden
    (lambda: worded(Link(rect=WHERE, url="http://example.com/"), TYPED), False),
    (lambda: worded(FreeText(text=TYPED, rect=WHERE), kind="/Popup"), False),  # the window of another note
])
def test_which_notes_count(make_pdf, note, counts):
    doc = read_pdf(noted(make_pdf("x.pdf"), note()))
    assert doc.notes == ({1: 1} if counts else {}) and doc.forms == {}


def test_notes_are_counted_on_their_own_page(make_pdf):
    path = noted(make_pdf("x.pdf", lab_page(), lab_page(), lab_page()), FreeText(text="a", rect=WHERE), page=2)
    assert read_pdf(noted(path, FreeText(text="b", rect=WHERE), highlight(words="c"), page=1)).notes == {2: 2, 3: 1}


@pytest.mark.parametrize("page, more", [
    (caparra_page([GOOD]), {}), (aiic_page(KNEE), {"findings": True}), (lab_page(), {})])
def test_the_docket_says_that_notes_were_not_read(make_pdf, page, more):
    plain, fake = make(make_pdf("x.pdf", page), **more), FakeModel()
    result = make(noted(make_pdf("x.pdf", page), FreeText(text=TYPED, rect=WHERE)), fake=fake, **more)
    (read,) = result.documents
    assert "| x.pdf | 1 | Added notes | 1 written on top of the page and not read: use the original |" in result.text
    assert read.row.status == "Transcribed; 1 item not read, see page 1" and "**Not complete: 1 item" in result.text
    assert "777.7" not in result.text and not any(b"777.7" in request.content for request in fake.requests)
    assert read.results == plain.documents[0].results and read.reading == plain.documents[0].reading


def test_boxes_and_notes_have_a_line_each(make_pdf):
    path = noted(make_pdf("x.pdf", with_form(lab_page()), lab_page()), highlight(words=TYPED))
    result = make(noted(path, Text(text="a", rect=WHERE), Text(text="b", rect=WHERE), page=1))
    assert [(page, what, why.split()[0]) for page, what, why in rows(result)] == [
        ("1", "Form boxes", "1"), ("1", "Added notes", "1"), ("2", "Added notes", "2")]
    assert result.documents[0].row.status == "Transcribed; 3 items not read, see pages 1, 2"


def test_notes_on_a_scan_are_said_too(make_pdf):
    """Words put on top of a scan can be read by the user, and are easy to miss."""
    result = make(make_pdf("good.pdf"), noted(make_pdf("x.pdf", scanned_page()), FreeText(text=TYPED, rect=WHERE)))
    assert result.documents[1].row.status.code == "scan_no_text" and rows(result, 2)[0][1] == "Added notes"


# --- what the docket says of boxes ---

@pytest.mark.parametrize("page, more", [
    (caparra_page([GOOD]), {}), (aiic_page(KNEE), {"findings": True}), (lab_page(), {})])
def test_the_docket_says_that_boxes_were_not_read(make_pdf, page, more):
    """Read by either template, or by the model."""
    plain = make(make_pdf("x.pdf", page), **more)
    result = make(make_pdf("x.pdf", with_form(page)), **more)
    (read,), status = result.documents, result.documents[0].row.status
    assert rows(result) == [said()] and rows(plain) == []
    assert status == "Transcribed; 1 item not read, see page 1" and status.details["pages"] == [1]
    assert "**Not complete: 1 item not read, see page 1.** See Rejected, below." in result.text
    assert "| x.pdf | 1 | Form boxes | 1 filled in and not read: use the original |" in result.text
    assert TYPED not in result.text and "777.7" not in result.text
    assert read.results == plain.documents[0].results and read.reading == plain.documents[0].reading
    assert not result.unfinished


def test_each_page_has_its_line_and_its_count(make_pdf):
    two = with_form(lab_page(), typed, lambda pdf: typed(pdf, name="b", y=200))
    result = make(make_pdf("x.pdf", two, lab_page(), with_form(lab_page(), lambda pdf: typed(pdf, name="c"))))
    assert rows(result) == [said(2), said(1, "3")]
    assert result.documents[0].row.status == "Transcribed; 2 items not read, see pages 1, 3"


def test_it_is_added_to_what_else_was_not_read(make_pdf):
    path = make_pdf("x.pdf", caparra_page([GOOD, "SODIUM......MMOL/L....... NEGATIVE [ * ] 136 145", "SPECIMEN HEMOLYZED"]),
                    with_form(caparra_page(["GLUCOSE.....MG/DL........  104  [ * ]  70  99"]), typed))
    result = make(path)
    (read,) = result.documents
    others = [r for r in read.rejected if r.what not in ("Form boxes", "Added notes")]
    details = read.row.status.details
    assert others and rows(result) == [said(page="2")] and details["items"] == len(others) + 1
    assert details["pages"] == sorted({int(r.page) for r in read.rejected}) and 2 in details["pages"]
    assert details["notes"] == 1 and read.notice in result.text


def test_a_report_whose_results_are_all_in_boxes(make_pdf):
    """It must not look like a report without results."""
    result = make(make_pdf("x.pdf", with_form(lab_page(rows=[]))), fake=FakeModel(lab_default=NO_ROWS))
    assert "No test results could be read." in result.text and "No test results found." not in result.text


@pytest.mark.parametrize("page, options, code", [
    (scanned_page(), {}, "scan_no_text"),
    (scan_with_text(["SOME TEXT THAT A SCANNER PUT BEHIND THE PICTURE"]), {}, "scan_hidden_text"),
    (lab_page(), {"fake": FakeModel(default=dict(CLASSIFY_LAB, doc_type="other"))}, "not_in_v1"),
    (lab_page(), {"fake": FakeModel(default="nonsense")}, "model_output_invalid"),
    (lab_page(), {"model": None}, "needs_model"),
])
def test_it_is_said_of_a_document_that_was_not_transcribed(make_pdf, page, options, code):
    good = make_pdf("good.pdf", caparra_page([GOOD]))
    result = make(good, make_pdf("x.pdf", with_form(page)), **options)
    assert result.documents[1].row.status.code == code and rows(result, 2) == [said()] and rows(result) == []
    assert "| x.pdf | 1 | Form boxes |" in result.text


def test_a_repeated_file_says_it_once(make_pdf, tmp_path):
    first, again = make_pdf("1.pdf", with_form(caparra_page([GOOD]))), tmp_path / "2.pdf"
    again.write_bytes(first.read_bytes())
    result = make(first, again)
    assert rows(result) == [said()] and rows(result, 2) == [] and result.documents[1].row.status.code == "same_file"


def test_the_same_results_still_say_it(make_pdf):
    result = make(make_pdf("1.pdf", caparra_page([GOOD])), make_pdf("2.pdf", with_form(caparra_page([GOOD]))))
    assert result.documents[1].row.status == "Transcribed; 1 item not read, see page 1; same results as document 1 (1.pdf)"


def test_the_command_says_it_too(make_pdf, tmp_path, capsys):
    out = tmp_path / "d.md"
    assert command(out, make_pdf("x.pdf", with_form(caparra_page([GOOD])))) == 0
    assert "Form boxes | 1 filled in and not read" in out.read_text()
    shown_there = capsys.readouterr()
    assert "777.7" not in shown_there.out + shown_there.err


def test_the_model_is_not_told_what_is_in_the_boxes(make_pdf):
    """Nothing of it could be checked against the page's text."""
    fake = FakeModel()
    make(make_pdf("x.pdf", with_form(lab_page())), fake=fake)
    assert fake.requests and not any(b"777.7" in request.content for request in fake.requests)


# --- in the web GUI ---

def test_the_gui_says_it_in_every_place(person, make_pdf):
    path = noted(make_pdf("x.pdf", with_form(caparra_page([GOOD]))), FreeText(text=TYPED, rect=WHERE))
    person.send("x.pdf", path.read_bytes())
    person.read_all()
    words = shown(person.get("/").text)
    (document,) = person.run.documents
    assert document["status"]["code"] == TRANSCRIBED and document["status"]["details"]["items"] == 2
    assert "Form boxes 1 filled in and not read: use the original" in words and "2 items not read" in words
    assert "Added notes 1 written on top of the page and not read: use the original" in words
    assert 'id="attention"' in person.get("/").text and "777.7" not in words
