"""Every status a document can have and every reason for not reading something,
each with a fixed code (spec section 28). A program decides by the code; the
text is the docket's, in English, and only for showing.

A code never changes its meaning. A new status or reason is added to the tables
here, and nowhere else is such a text written."""


class Coded(str):
    """Text for the docket that also carries its code and, apart, what varies:
    counts, page numbers, another document's number, words quoted from a page."""
    code: str
    details: dict

    def __new__(cls, text="", code="", details=None):
        self = super().__new__(cls, text)
        self.code, self.details = code, details or {}
        return self


def after(words: str, reason: Coded) -> Coded:
    """The same reason, with these words of the docket before its text."""
    return Coded(words + reason, reason.code, reason.details)


# ---------------------------------------------------------------- statuses

TRANSCRIBED = "transcribed"

STATUSES = {
    "scan_no_text": "Not transcribed: no text layer (scanned)",
    "scan_hidden_text": "Not transcribed: scanned; the text behind the picture cannot be trusted",
    "not_opened": "Not transcribed: could not be opened ({reason})",
    "needs_model": "Not transcribed: needs the model, and {reason}",
    "template_error": "Not transcribed: a template stopped with an error ({kind})",
    "model_output_invalid": "Not transcribed: model output invalid",
    "copy_mismatch": "Not transcribed: the text copied does not match the page",
    "template_refused": "Not transcribed: {reason}",
    "not_in_v1": "Not transcribed in v1: not a blood or urine lab result",
    "same_file": "Not repeated: the same file as document {document} ({name})",
}


def not_read(items: int, pages: list[int]) -> str:
    """What was not read in a document that was transcribed. Empty for nothing."""
    if not items:
        return ""
    return (f"{items} item{'s' * (items > 1)} not read, "
            f"see page{'s' * (len(pages) > 1)} {', '.join(map(str, pages))}")


def status(code: str, **details) -> Coded:
    """A status other than "transcribed". A `reason` among the details is Coded."""
    return Coded(STATUSES[code].format(**details), code, details)


def transcribed(items: int = 0, pages: list[int] = (), notes: int = 0,
                document: int = 0, name: str = "") -> Coded:
    """items, pages: what was not read, and where. notes: how many the lab
    printed. document, name: the one with the same results, if there is one."""
    parts = ["Transcribed", not_read(items, pages),
             f"{notes} note{'s' * (notes > 1)} by the lab" if notes else "",
             f"same results as document {document} ({name})" if document else ""]
    return Coded("; ".join(filter(None, parts)), TRANSCRIBED,
                 dict(items=items, pages=list(pages), notes=notes, document=document, name=name))


# ---------------------------------------------------------------- reasons

REASONS = {
    # A file that could not be opened.
    "file_not_readable": "not readable",
    "file_locked": "password-protected",
    "file_damaged": "not a PDF, or damaged",
    "file_no_pages": "has no pages",
    "file_text_unreadable": "text could not be read",
    "file_pages_missing": "damaged: not all of its pages can be read",
    # No model to read it with.
    "model_not_named": "no model name was given",
    "model_not_served": "the one named is not served",
    "model_unreachable": "it could not be reached",
    # What the model answered.
    "answer_invalid": "model output invalid",
    "field_not_on_page": "not found on page 1",
    "patient_not_labeled": 'not printed beside a word such as "Patient"',
    "test_name_missing": "no test name",
    "value_missing": 'no value for "{test}"',
    "test_name_not_on_page": 'test name "{test}" not found on the page',
    "value_not_on_line": 'value "{given}" not on the same line as "{test}"',
    "unit_not_on_line": 'unit "{given}" not on the same line as "{test}"',
    "range_not_on_line": 'reference range "{given}" not on the same line as "{test}"',
    "flag_not_on_line": 'flag "{given}" not on the same line as "{test}"',
    "value_many_numbers": 'value "{given}" is more than one number',
    "value_is_a_unit": 'value "{given}" is a unit',
    "unit_is_not_one": 'unit "{given}" is not a unit',
    "flag_is_not_one": 'flag "{given}" is not a flag',
    "line_already_copied": 'the line of "{test}" was already copied',
    "value_elsewhere": 'value "{given}" is not where the result of "{test}" is printed',
    "line_not_all_copied": 'also printed on the line of "{test}" and not copied: "{left}"',
    "line_left_out": "the model did not copy it: it may be a test",
    # A page, on either route.
    "page_no_text": "no text on this page: it may be a scan",
    "form_not_read": "{count} filled in and not read: use the original",
    "note_not_read": "{count} written on top of the page and not read: use the original",
    # A report or a reading that its template refuses.
    "report_no_text": "no text in the file: it may be a scan",
    "report_other_layout": "the column headings were not found: the layout is different",
    "report_date_not_real": "the date under '{label}' is not a real date",
    "report_no_single_date": "no single date under '{label}'",
    "report_many_patients": "more than one patient's name in the file",
    "report_no_tests": "no tests were found",
    "reading_many_pages": "more than one page: this template has only been checked on one",
    "reading_other_top": "the lines at the top are different",
    "reading_no_last_line": "the last line of the page was not found",
    "reading_no_impression": "no IMPRESSION heading",
    "reading_empty_impression": "nothing under the IMPRESSION heading",
    "reading_heading_twice": "a heading is printed twice: it may hold more than one exam",
    "reading_no_exam": "no exam name above the first heading",
    "reading_private_number": "the PIN, the record number or the date of birth is printed where it was not expected",
    # A page or a line of a lab report that its template does not read.
    "page_other_layout": "this page is not in the layout of this lab's results",
    "page_no_patient": "the patient's name was not found on this page",
    "page_repeated": "the same page as page {page}",
    "page_same_results": "the same results as page {page}",
    "line_outside_table": "outside the table of results",
    "line_no_dots": "no dots after the name",
    "line_mark_disagrees": "asterisk disagrees with the range",
    "line_mark_odd": "brackets or asterisk not as expected",
    "line_value_not_number": "result is not a number but its range is",
    "line_no_value": "no result",
    "line_value_unknown": "result not recognized",
    "line_value_touches_dots": "result touches the dots",
    "line_range_unknown": "range not recognized",
    "line_range_one_number": "range has only one number",
    "line_range_upside_down": "range is upside down",
    "line_range_other_unit": "range is in another unit",
    "line_unit_unknown": "unit not recognized",
    "line_name_or_unit": "name and unit cannot be told apart",
    "line_maybe_guide": "could be a guide line, not a result",
    "line_not_as_printed": "not on the printed line as the template gave it",
    # A part of a reading that its template does not read.
    "section_empty": "nothing under the heading",
    "section_unknown": "heading not known to this template",
    "note_not_usual": "it says more than the usual note",
    "signature_missing": "no signature line: the reading may not be final",
    "text_after_signature": "not expected there: it may be an addition",
    "text_below_last_line": "not expected there",
}


def reason(code: str, **details) -> Coded:
    return Coded(REASONS[code].format(**details), code, details)
