"""What Review shows: what a run read, as it is kept in its database, and what
in it needs attention. It is made from the structured result, never from the
docket's text."""
from md_visit_docket.codes import TRANSCRIBED
from md_visit_docket.docket import NOT_PRINTED, NOT_READ
from md_visit_docket.templates.common import ROLES

# Which group of "Needs attention" each status is in. "transcribed" depends on
# its details, and "not_in_v1" is only in the list of documents.
GROUPS = {"not_opened": "unfinished", "needs_model": "unfinished", "template_error": "unfinished",
          "template_refused": "refused", "model_output_invalid": "fault", "copy_mismatch": "fault",
          "scan_no_text": "scans", "scan_hidden_text": "scans", "same_file": "same_file"}
ORDER = ("unfinished", "patients", "not_read", "refused", "fault", "scans", "same_file", "same_results")


def _outline(reading, findings: bool) -> dict:
    """What the docket says of each part of a reading, in its order."""
    parts = []
    for role in ROLES:
        printed = any(s.role == role for s in reading.sections)
        flagged = any(f["what"].upper() == f"SECTION {role.upper()}" for f in reading.flagged)
        state = "elsewhere" if printed and role == "Findings" and not findings else \
            "shown" if printed else "not_read" if flagged else "not_printed"
        parts.append({"role": role, "state": state})
    return {"parts": parts, "left_out": list(reading.left_out)}


def _items(read, findings: bool):
    """(page, kind, fields) of everything copied that the docket shows, in order."""
    row, reading = read.row, read.reading
    heading = {"patient": row.patient, "service_date": row.service_date, "origin": row.source}
    if reading:
        heading.update(exam=reading.exam, physician=reading.physician, signed_by=reading.signed_by)
    if row.status.code == TRANSCRIBED or set(heading.values()) - {NOT_PRINTED, NOT_READ}:
        yield 1, "heading", heading
    if row.status.code != TRANSCRIBED:
        return
    for note in read.notes:
        yield note["page"], "note", {"where": note["where"], "text": note["text"]}
    for r in read.results:
        yield r.page, "row", {"test_name": r.test_name, "value": r.value, "unit": r.unit,
                              "reference_range": r.reference_range, "flag": r.flag}
    if reading:  # its template reads one page
        for role in ROLES:
            for s in reading.sections:
                if s.role == role and (findings or role != "Findings"):
                    yield 1, "section", {"role": role, "heading": s.heading, "paragraphs": list(s.paragraphs)}


def to_keep(documents, findings: bool) -> list[dict]:
    """What is kept of each document that was read, for `Run.end`."""
    return [dict(status=d.row.status, patient=d.row.patient, service_date=d.row.service_date, origin=d.row.source,
                 page_count=str(d.row.pages), template=d.template,
                 outline=_outline(d.reading, findings) if d.reading else None,
                 items=list(_items(d, findings)),
                 rejected=[(r.page, r.what, r.reason) for r in d.rejected])
            for d in documents]


def counted(documents: list[dict]) -> dict:
    """How many items there are, how many have a mark, and how many do not match."""
    marks = [item["mark"] for d in documents for item in d["copied"]]
    return {"count": len(marks), "checked": sum(m is not None for m in marks), "wrong": marks.count("differs")}


def find(documents: list[dict], number: int) -> tuple[dict, int] | None:
    """The document of an item, and the item's place in it."""
    for d in documents:
        for place, item in enumerate(d["copied"]):
            if item["id"] == number:
                return d, place
    return None


def attention(documents: list[dict], patients: list) -> list[dict]:
    """The groups that have something, each with its documents."""
    groups = {name: [] for name in ORDER}
    for d in documents:
        if not d["status"]:
            continue
        code, details = d["status"]["code"], d["status"]["details"]
        if code in GROUPS:
            groups[GROUPS[code]].append(d)
        if code == TRANSCRIBED and details["items"]:
            groups["not_read"].append(d)
        if code == TRANSCRIBED and details["document"]:
            groups["same_results"].append(d)
    if patients:
        by_number = {d["position"]: d for d in documents}
        groups["patients"] = [{"patient": name, "documents": [by_number[n] for n in numbers]}
                              for name, numbers in patients]
    return [{"name": name, "found": groups[name]} for name in ORDER if groups[name]]
