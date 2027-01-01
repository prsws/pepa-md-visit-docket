"""The AIIC template, alone and inside the docket, on invented pages only."""
import datetime

import pytest

from aiic_pages import BORN, KNEE, NOTE, PIN, RECORD, SCAN, SIGNED, TOP, aiic_page
from conftest import FakeModel, local_resolver
from md_visit_docket import cli
from md_visit_docket.classify import _from_reading
from md_visit_docket.docket import _quoted
from md_visit_docket.pdftext import read_pdf
from md_visit_docket.templates import NotReadable, NotThisLab, img_aiic
from md_visit_docket.templates.__main__ import main as try_templates

SECRETS = (PIN, RECORD, BORN)


@pytest.fixture
def reading(make_pdf):
    return lambda body, **change: img_aiic.read(make_pdf("reading.pdf", aiic_page(body, **change)))


def without(body, start):
    return [line for line in body if not line.startswith(start)]


def after(body, start, *new):
    i = next(i for i, line in enumerate(body) if line.startswith(start)) + 1
    return [*body[:i], *new, *body[i:]]


def texts(got):
    return {s.heading: s.paragraphs for s in got.sections}


# ---------------------------------------------------------------- reading

def test_a_reading_is_copied_word_for_word(reading):
    got = reading(KNEE)
    assert (got.template, got.source) == ("img-aiic-v1", "Advanced Imaging & Interventional Center")
    assert (got.patient, got.date_printed, got.physician) == ("DOE, INVENTED A (F)", "MARCH 5, 2031", "NOBODY, INVENTED")
    assert (got.exam, got.signed_by) == ("INVENTED KNEE SERIES", "Nobody At All, M.D.")
    assert texts(got) == {
        "CLINICAL INDICATION": ["Invented reason for a test page."],
        "COMPARISON": ["None, this page is invented."],
        "FINDINGS": ["The first invented sentence is long enough to go on to the next line of the page, as a "
                     "well-known sentence does. It measures <3 mm.", "A second invented paragraph."],
        "IMPRESSION": ["1. Nothing here is real.", "2. This is a test page."]}
    assert got.left_out == ["DIAGNOSIS CODE", "TECHNIQUE", "NOTE"] and got.flagged == []


def test_the_other_set_of_headings(reading):
    got = reading(SCAN)
    assert texts(got) == {"HISTORY": ["Invented history."],
                          "FINDINGS": ["An invented measurement of 77 units."],
                          "IMPRESSION": ["1. Invented conclusion."]}
    assert got.signed_by == "Nobody At All, M.D." and got.flagged == []


def test_a_page_with_no_pin(reading):
    assert reading(KNEE, pin=None).physician == "NOBODY, INVENTED"


def test_bold_words_inside_a_text_are_not_a_heading(reading):
    got = reading(after(KNEE, "*FINDINGS", "*Left side:* invented.", "*Important* words."))
    assert texts(got)["FINDINGS"][:2] == ["Left side: invented.", "Important words."] and got.flagged == []


# ---------------------------------------------------------------- keeping the rest and saying what is missing

@pytest.mark.parametrize("body, what, why", [
    (after(KNEE, "2. ", "*ADDENDUM:*", "Something was added."), "Section ADDENDUM", "heading not known"),
    (after(KNEE, "2. ", "*RECOMMENDATION*", "Something else."), "Section RECOMMENDATION", "heading not known"),
    ([*KNEE, "Addendum: something was added."], "Text after the signature", "may be an addition"),
    (without(KNEE, "Electronically"), "Signature", "may not be final"),
    (after(KNEE, "*NOTE", "The impression was changed by telephone."), "Section NOTE", "more than the usual note"),
    (after(without(SCAN, "An invented meas"), "*TECH"), "Section FINDINGS", "nothing under the heading"),
])
def test_what_is_not_read_is_flagged(reading, body, what, why):
    got = reading(body)
    assert [f["what"] for f in got.flagged] == [what] and why in got.flagged[0]["reason"]
    assert texts(got)["IMPRESSION"][0].startswith("1. ")
    assert not any("added" in p or "telephone" in p for ps in texts(got).values() for p in ps)


def test_text_below_the_last_line_is_flagged(reading):
    assert [f["what"] for f in reading(KNEE, below="More invented text.").flagged] == ["Text below the last line"]


# ---------------------------------------------------------------- stopping

@pytest.mark.parametrize("body, change, why", [
    (without(KNEE, "*IMPRESSION"), {}, "no IMPRESSION"),
    (without(without(KNEE, "1. "), "2. "), {}, "nothing under the IMPRESSION"),
    (after(KNEE, "2. ", "SECOND INVENTED EXAM", "*IMPRESSION:*", "1. Another."), {}, "printed twice"),
    (KNEE[1:], {}, "no exam name"),
    (KNEE, {"top": TOP[1:]}, "lines at the top"),
    (KNEE, {"top": [*TOP[:3], "Date: 5/3/2031", TOP[4]]}, "lines at the top"),
    (KNEE, {"footer": "Created by something else"}, "last line"),
    (KNEE, {"page": "Page 1 / 2"}, "last line"),
    (after(KNEE, "2. ", f"3. Enter PIN {PIN}."), {}, "the PIN, the record number or the date of birth"),
    (after(KNEE, "2. ", f"3. See {RECORD}."), {}, "the PIN, the record number or the date of birth"),
    (after(KNEE, "2. ", f"3. Born {BORN}."), {}, "the PIN, the record number or the date of birth"),
    (after(KNEE, "2. ", f"*CODE {PIN}:*", "Invented."), {}, "the PIN, the record number or the date of birth"),
])
def test_stops_when_it_cannot_be_sure(reading, body, change, why):
    with pytest.raises(NotReadable, match=why) as stop:
        reading(body, **change)
    assert not any(secret in str(stop.value) for secret in SECRETS)


def test_stops_on_two_pages(make_pdf):
    with pytest.raises(NotReadable, match="more than one page"):
        img_aiic.read(make_pdf("two.pdf", aiic_page(KNEE), aiic_page(KNEE)))


def test_the_same_page_without_the_logo_is_not_this_clinic(reading):
    with pytest.raises(NotThisLab, match="logo"):
        reading(KNEE, logo=False)


# ---------------------------------------------------------------- the docket

def docket(tmp_path, *paths, options=(), environ=None):
    fake, out = FakeModel(), tmp_path / "docket.md"
    code = cli.main([*map(str, paths), "-o", str(out), *options], now=datetime.datetime(2031, 3, 9, 8, 0),
                    http=fake.client(), resolve=local_resolver, environ=environ or {})
    return code, out.read_text(), fake


def test_the_reading_in_the_docket(make_pdf, tmp_path):
    code, text, fake = docket(tmp_path, make_pdf("knee.pdf", aiic_page(KNEE)), options=["--findings"])
    assert code == 0 and fake.requests == []
    assert ("| 1 | knee.pdf | DOE, INVENTED A (F) | MARCH 5, 2031 "
            "| Advanced Imaging & Interventional Center (from its logo) | 1 | Transcribed |") in text
    section = text[text.index("## Reading"):text.index("## Rejected")]
    assert section == """## Reading \u2014 knee.pdf
Read by the template img-aiic-v1, without a model.

- Exam: INVENTED KNEE SERIES
- Date: MARCH 5, 2031
- Physician: NOBODY, INVENTED
- Signed by: Nobody At All, M.D.

### Reason for exam (printed as CLINICAL INDICATION)

> Invented reason for a test page.

### Comparison

> None, this page is invented.

### Impression

> 1. Nothing here is real.
>
> 2. This is a test page.

### Findings

> The first invented sentence is long enough to go on to the next line of the page, as a well-known sentence does. It measures <3 mm.
>
> A second invented paragraph.

Printed but not copied: DIAGNOSIS CODE, TECHNIQUE, NOTE.

"""
    assert "Templates: img-aiic-v1" in text and "## Rejected\nNone." in text


def test_the_findings_are_left_out_unless_asked_for(make_pdf, tmp_path):
    _, text, _ = docket(tmp_path, make_pdf("knee.pdf", aiic_page(KNEE)))
    assert "### Findings" not in text and "invented sentence" not in text and "second invented paragraph" not in text
    assert ("> 2. This is a test page.\n\nThe findings are in the original report and are not reprinted here.\n\n"
            "Printed but not copied: ") in text


def test_birth_date_record_and_pin_never_reach_the_docket(make_pdf, tmp_path):
    bodies = [KNEE, SCAN, [*KNEE, f"PIN: {PIN}"], after(KNEE, "2. ", f"3. {RECORD}"), after(KNEE, "2. ", "*OTHER:*", PIN),
              after(KNEE, "2. ", f"*CODE {PIN}:*", "x"), after(KNEE, "2. ", f"3. Born {BORN}.")]
    paths = [make_pdf(f"{n}.pdf", aiic_page(b)) for n, b in enumerate(bodies)]
    paths.append(make_pdf("top.pdf", aiic_page(KNEE, top=[*TOP[:2], f"Record {RECORD}", *TOP[3:]])))
    text = "".join(docket(tmp_path, *paths, options=o)[1] for o in ([], ["--findings", "--force"]))
    assert not any(secret in text for secret in SECRETS)


def test_what_is_missing_is_announced_first(make_pdf, tmp_path):
    body = without(after(without(SCAN, "An invented meas"), "1. ", "*ADDENDUM:*", "Added."), "*HISTORY")
    _, text, _ = docket(tmp_path, make_pdf("x.pdf", aiic_page(body)))
    assert "| Transcribed; 2 items not read, see page 1 |" in text
    assert text.index("**Not complete: 2 items not read, see page 1.**") < text.index("### Impression")
    assert "### Findings\n\n(not read)" in text and "### Comparison\n\n(not printed)" in text
    assert "| x.pdf | 1 | Section ADDENDUM | not read: heading not known to this template |" in text
    assert "Added." not in text


def test_a_reading_that_cannot_be_read_does_not_go_to_the_model(make_pdf, tmp_path):
    path = make_pdf("x.pdf", aiic_page(without(KNEE, "*IMPRESSION")))
    _, text, fake = docket(tmp_path, path, environ={"PEPA_DOCKET_MODEL": "test-model"})
    assert fake.requests == [] and "| Not transcribed: no IMPRESSION heading |" in text and "## Reading" not in text


def test_text_that_is_not_on_the_page_is_not_shown(make_pdf):
    doc = read_pdf(make_pdf("x.pdf", aiic_page(KNEE)))
    got = img_aiic.read(doc.path)
    assert _from_reading(doc, got).row.status == "Transcribed"
    got.sections[-1].paragraphs[0] = "1. Something else."
    result = _from_reading(doc, got)
    assert result.reading is None and "does not match the page" in result.row.status


@pytest.mark.parametrize("paragraphs, want", [
    (["1. One.", "2. Two."], ["> 1. One.", ">", "> 2. Two."]),
    (["1. One.", "1. Again."], ["> 1. One.", ">", "> 1\\. Again."]),
    (["1. One.", "Between.", "3. Three."], ["> 1. One.", ">", "> Between.", ">", "> 3. Three."]),
    (["A *star*, a_b and [x]"], ["> A \\*star\\*, a\\_b and \\[x\\]"]),
    (["- 2 mm", "<3 mm, <b>"], ["> \\- 2 mm", ">", "> <3 mm, \\<b>"]),
])
def test_markdown_does_not_change_what_is_shown(paragraphs, want):
    assert _quoted(paragraphs) == want


def test_the_screen_shows_no_text(make_pdf, capsys):
    assert try_templates([str(make_pdf("x.pdf", aiic_page(without(KNEE, "Electronically"))))]) == 0
    assert capsys.readouterr().out == ("img-aiic-v1: sections read: 4   items not read: 1\n"
                                       "  page 1: no signature line: the reading may not be final\n")
