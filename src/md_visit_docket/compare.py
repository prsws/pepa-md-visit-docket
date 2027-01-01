"""Checks across the documents of one docket: the same file or the same results
twice, and names that may not belong to one person. Nothing here changes what
was copied; it only says what should be looked at."""
from md_visit_docket.classify import Processed, _row
from md_visit_docket.codes import status, transcribed
from md_visit_docket.docket import NOT_PRINTED, NOT_READ
from md_visit_docket.templates.common import same_person


def label(number, name) -> str:
    return f"document {number} ({name})"


def same_file(docs) -> dict[int, Processed]:
    """Position of each file whose bytes were already seen: its row. It is
    listed, and its results are not copied a second time."""
    first, found = {}, {}
    for i, doc in enumerate(docs):
        if doc.problem:
            continue
        j = first.setdefault(doc.sha256, i)
        if j != i:
            found[i] = Processed(_row(
                doc, status=status("same_file", document=j + 1, name=docs[j].name),
                patient=NOT_READ, service_date=NOT_READ, source=NOT_READ))
    return found


def _content(p):
    """What a document says, its page numbers aside. None when there is nothing."""
    if p.reading:
        r = p.reading
        return (r.patient, r.date_printed, r.exam, r.signed_by,
                tuple((s.heading, *s.paragraphs) for s in r.sections))
    if p.results:
        return (p.row.patient, p.row.service_date, p.row.source,
                tuple((r.test_name, r.value, r.unit, r.reference_range, r.flag) for r in p.results))
    return None


def mark_same_results(processed) -> None:
    """Different files with the same results are both kept, and the later one says so."""
    first = {}
    for i, p in enumerate(processed):
        content = _content(p)
        j = first.setdefault(content, i)
        if content is not None and j != i:
            p.repeats = label(j + 1, processed[j].row.name)
            p.row.status = transcribed(**{**p.row.status.details, "document": j + 1,
                                          "name": processed[j].row.name})


def different_patients(processed) -> list[tuple[str, list[int]]]:
    """The names printed and their documents, when any two may not be one person's."""
    names = {}
    for number, p in enumerate(processed, 1):
        if p.row.patient not in (NOT_PRINTED, NOT_READ):
            names.setdefault(p.row.patient, []).append(number)
    if all(same_person(a, b) for a in names for b in names if a != b):
        return []
    return list(names.items())
