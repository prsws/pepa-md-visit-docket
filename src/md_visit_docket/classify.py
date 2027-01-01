"""One document through the pipeline (spec section 5): text-layer check, then
the templates, which need no model. Only a document no template recognizes
goes to the model: classification, copied fields checked word for word, then
its extractor."""
from dataclasses import dataclass, field

from md_visit_docket.codes import TRANSCRIBED, Coded, after, not_read, reason, status, transcribed
from md_visit_docket.docket import NOT_READ, DocumentRow, RejectedItem
from md_visit_docket.endpoint import ModelOutputInvalid
from md_visit_docket.extractors import extractor_for
from md_visit_docket.extractors.lab import ResultRow
from md_visit_docket.prompts import CLASSIFY_ID, CLASSIFY_PROMPT, classify_message
from md_visit_docket.schemas import Classification
from md_visit_docket.templates import NotReadable, Reading, read_with_template
from md_visit_docket.verify import labeled_as_patient, normalize, on_page

# (field in the model's reply, field in the Documents row, label in Rejected)
COPIED_FIELDS = (
    ("patient_name", "patient", "Patient name"),
    ("service_date", "service_date", "Service date"),
    ("source_name", "source", "Origin"),
)


NOT_OPENED = "Not read"
NEEDS_MODEL = "Needs the model"


@dataclass
class Processed:
    row: DocumentRow
    rejected: list = field(default_factory=list)
    results: list = field(default_factory=list)
    doc_type: str | None = None
    template: str = ""  # id of the lab template that read it
    notice: str = ""    # what the template could not read
    reading: Reading | None = None  # an imaging study
    notes: list = field(default_factory=list)  # what else the lab printed
    repeats: str = ""   # the document with the same results
    unfinished: str = ""  # NOT_OPENED or NEEDS_MODEL: another run may read it


def _row(doc, **fields) -> DocumentRow:
    return DocumentRow(name=doc.name, pages=doc.page_count or NOT_READ,
                       sha256=doc.sha256 or NOT_READ, **fields)


def _range(low: str, high: str) -> str:
    """Two printed columns in one cell. A dash joins them; nothing else is added."""
    return f"{low} - {high}" if high else low


def _pages(rejected) -> list[int]:
    return sorted({int(item.page) for item in rejected})


def _from_reading(doc, reading) -> Processed:
    """A template's reading as the docket shows it. Every text copied must be
    in the page's own text, spaces aside, or nothing is shown."""
    page = "".join(normalize("\n".join(doc.pages)).split())
    texts = [reading.patient, reading.date_printed, reading.exam, reading.physician,
             reading.signed_by, *(p for s in reading.sections for p in s.paragraphs)]
    if not all("".join(normalize(t).split()) in page for t in texts):
        return _not_read(doc, status("copy_mismatch"))
    rejected = [RejectedItem(doc.name, f["page"], f["what"], after("not read: ", f["reason"]))
                for f in reading.flagged]
    row = _row(doc, status=transcribed(len(rejected), _pages(rejected)),
               patient=reading.patient, service_date=reading.date_printed,
               source=f"{reading.source} (from its logo)")
    return Processed(row, rejected, [], "imaging_reading", reading.template,
                     not_read(len(rejected), _pages(rejected)), reading)


def _from_report(doc, report) -> Processed:
    """A template's report as the docket shows it. Each field must be on the
    line the template says it came from, or the row goes to Rejected."""
    rows, rejected = [], []
    for r in report.rows:
        fields = [r[f] for f in ("test_name", "value", "unit", "low", "high")]
        if not all(on_page(f, r["printed_line"]) for f in fields if f) \
                or not (r["test_name"] and r["value"]):
            rejected.append(RejectedItem(
                doc.name, r["page"], f'Row "{r["test_name"]}"',
                reason("line_not_as_printed")))
            continue
        rows.append(ResultRow(int(r["page"]), r["test_name"], r["value"],
                              r["unit"], _range(r["low"], r["high"]), None))
    for f in report.flagged:
        what = f'Line "{f["printed_line"]}"' if f["printed_line"] else "Page"
        rejected.append(RejectedItem(doc.name, f["page"], what,
                                     after("not read: ", f["reason"])))
    page = "".join(normalize("\n".join(doc.pages)).split())
    patient = report.patient if "".join(normalize(report.patient).split()) in page else ""
    row = _row(doc, status=transcribed(len(rejected), _pages(rejected), len(report.notes)), patient=patient or NOT_READ, source=report.lab,
               service_date=f"{report.date_printed} ({report.date_label})")
    return Processed(row, rejected, rows, "lab_result", report.template,
                     not_read(len(rejected), _pages(rejected)), notes=report.notes)


def _not_read(doc, why: Coded, unfinished: str = "") -> Processed:
    """A document of which nothing is known: nobody looked."""
    return Processed(_row(doc, status=why, patient=NOT_READ, service_date=NOT_READ,
                          source=NOT_READ), unfinished=unfinished)


def say_unread(doc, processed: Processed) -> Processed:
    """Add to Rejected each page with filled form boxes or with notes on top, on
    either route. What is in them is not repeated."""
    if processed.row.status.code == "same_file":  # said at the first one
        return processed
    found = [RejectedItem(doc.name, str(page), what, why)
             for page in sorted({*doc.forms, *doc.notes})
             for what, why in (
                 ("Form boxes", page in doc.forms and reason("form_not_read", count=doc.forms[page])),
                 ("Added notes", page in doc.notes and reason("note_not_read", count=doc.notes[page])))
             if why]
    processed.rejected += found
    status = processed.row.status
    if found and status.code == TRANSCRIBED:
        items = status.details["items"] + len(found)
        pages = sorted({*status.details["pages"], *_pages(found)})
        processed.row.status = transcribed(**{**status.details, "items": items, "pages": pages})
        processed.notice = not_read(items, pages)
    return processed


def needs_model(doc, why: Coded) -> Processed:
    """A document no template recognizes, when there is no model to read it."""
    return _not_read(doc, status("needs_model", reason=why), NEEDS_MODEL)


def process_without_model(doc) -> Processed | None:
    """A scan, or a document a template recognizes. None: the model is needed."""
    if doc.problem:
        return _not_read(doc, status("not_opened", reason=doc.problem), NOT_OPENED)
    if doc.hidden_text:
        return _not_read(doc, status("scan_hidden_text"))
    if not doc.has_text_layer:
        return _not_read(doc, status("scan_no_text"))
    try:
        report = read_with_template(doc.path)
    except NotReadable as e:
        return _not_read(doc, status("template_refused", reason=e.reason))
    except Exception as e:  # a fault in a template must not stop the other files
        return _not_read(doc, status("template_error", kind=type(e).__name__), NOT_OPENED)
    if report is None:
        return None
    return (_from_reading if isinstance(report, Reading) else _from_report)(doc, report)


def process(doc, client) -> Processed:
    return process_without_model(doc) or process_with_model(doc, client)


def process_with_model(doc, client, asking=lambda page: None) -> Processed:
    """asking: told before each question which page it is about, or 0 when it
    is what kind of document this is."""
    asking(0)
    try:
        reply = client.ask(CLASSIFY_ID, CLASSIFY_PROMPT,
                           classify_message(doc.page_count, doc.pages[0]),
                           Classification)
    except ModelOutputInvalid:
        result = _not_read(doc, status("model_output_invalid"))
        result.rejected.append(RejectedItem(doc.name, "1", "Classification",
                                            reason("answer_invalid")))
        return result
    row, rejected = _row(doc, status=Coded()), []
    for reply_field, row_field, label in COPIED_FIELDS:
        value = getattr(reply, reply_field)
        if value is None or not value.strip():
            continue  # stays "(not printed)"
        if not on_page(value, doc.pages[0]):
            rejected.append(RejectedItem(doc.name, "1", f'{label} "{value}"',
                                         reason("field_not_on_page")))
        elif row_field == "patient" and not labeled_as_patient(value, doc.pages[0]):
            row.patient = NOT_READ  # it may be the doctor's name
            rejected.append(RejectedItem(doc.name, "1", f'{label} "{value}"',
                                         reason("patient_not_labeled")))
        else:
            setattr(row, row_field, value)
    result = extractor_for(reply.doc_type).extract(doc, client, asking)
    row.status = result.status
    notice = ""
    if result.status.code == TRANSCRIBED:  # what was not read is announced, as a template does
        row.status = transcribed(len(result.rejected), _pages(result.rejected))
        notice = not_read(len(result.rejected), _pages(result.rejected))
    return Processed(row, rejected + result.rejected, result.rows,
                     reply.doc_type, notice=notice)
