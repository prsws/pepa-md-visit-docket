"""One document through the pipeline: text-layer check, classification,
copied fields checked word for word, then its extractor (spec section 5)."""
from dataclasses import dataclass, field

from md_visit_docket.docket import (
    STATUS_MODEL_OUTPUT_INVALID,
    STATUS_NO_TEXT_LAYER,
    DocumentRow,
    RejectedItem,
)
from md_visit_docket.endpoint import ModelOutputInvalid
from md_visit_docket.extractors import extractor_for
from md_visit_docket.prompts import CLASSIFY_ID, CLASSIFY_PROMPT, classify_message
from md_visit_docket.schemas import Classification
from md_visit_docket.verify import on_page

# (field in the model's reply, field in the Documents row, label in Rejected)
COPIED_FIELDS = (
    ("patient_name", "patient", "Patient name"),
    ("service_date", "service_date", "Service date"),
    ("source_name", "source", "Source"),
)


@dataclass
class Processed:
    row: DocumentRow
    rejected: list = field(default_factory=list)
    results: list = field(default_factory=list)
    doc_type: str | None = None


def process(doc, client) -> Processed:
    row = DocumentRow(name=doc.name, pages=doc.page_count, status="",
                      sha256=doc.sha256)
    if not doc.has_text_layer:
        row.status = STATUS_NO_TEXT_LAYER
        return Processed(row)
    try:
        reply = client.ask(CLASSIFY_ID, CLASSIFY_PROMPT,
                           classify_message(doc.page_count, doc.pages[0]),
                           Classification)
    except ModelOutputInvalid:
        row.status = STATUS_MODEL_OUTPUT_INVALID
        return Processed(row, [RejectedItem(doc.name, "1", "Classification",
                                            "model output invalid")])
    rejected = []
    for reply_field, row_field, label in COPIED_FIELDS:
        value = getattr(reply, reply_field)
        if value is None or not value.strip():
            continue  # stays "(not printed)"
        if on_page(value, doc.pages[0]):
            setattr(row, row_field, value)
        else:
            rejected.append(RejectedItem(doc.name, "1", f'{label} "{value}"',
                                         "not found on page 1"))
    result = extractor_for(reply.doc_type).extract(doc, client)
    row.status = result.status
    return Processed(row, rejected + result.rejected, result.rows,
                     reply.doc_type)
