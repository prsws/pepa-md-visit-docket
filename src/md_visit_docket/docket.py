"""Write the docket as Markdown (spec section 10)."""
import os
import re
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from md_visit_docket.templates.common import ROLES, Reading
from md_visit_docket.verify import normalize

NOT_PRINTED = "(not printed)"
NONE_PRINTED = "(none printed)"
NOT_READ = "(not read)"  # a template does not look for it; it may be printed

STATUS_TRANSCRIBED = "Transcribed"
STATUS_NO_TEXT_LAYER = "Not transcribed: no text layer (scanned)"
STATUS_HIDDEN_TEXT = ("Not transcribed: scanned; the text behind the picture "
                      "cannot be trusted")
STATUS_MODEL_OUTPUT_INVALID = "Not transcribed: model output invalid"


@dataclass
class DocumentRow:
    name: str
    pages: int | str
    status: str
    sha256: str
    patient: str = NOT_PRINTED
    service_date: str = NOT_PRINTED
    source: str = NOT_PRINTED


@dataclass
class RejectedItem:
    file: str
    page: str
    what: str
    reason: str
    document: int = 0  # its number in the docket, to tell equal names apart


@dataclass
class Footer:
    tool_version: str
    model: str
    prompts: str
    generated_at: str  # local time, "YYYY-MM-DD HH:MM"
    templates: str = ""  # ids of the lab templates used, if any


@dataclass
class Results:
    """One transcribed document's section."""
    name: str
    rows: list
    template: str = ""  # id of the template that read it; empty for the model
    notice: str = ""    # what was not read, shown beside the results
    reading: Reading | None = None  # an imaging study, in place of rows
    notes: list = field(default_factory=list)  # page, where, text: also printed by the lab
    repeats: str = ""   # the document with the same results, if there is one
    document: int = 0   # its number in the docket, to tell equal names apart


def cell(text) -> str:
    """Make any text safe inside one Markdown table cell."""
    text = " ".join(str(text).split())
    return text.replace("\\", "\\\\").replace("|", "\\|") or NOT_PRINTED


def _or(value, empty: str) -> str:
    """A field the lab did not print, spelled out."""
    if value is None or not str(value).strip():
        return empty
    return value


def _shared_names(documents) -> set[str]:
    """The names, as they look on the page, that more than one document has."""
    count = Counter(normalize(doc.name) for doc in documents)
    return {name for name, times in count.items() if times > 1}


def _told_apart(name: str, number: int, shared) -> str:
    """The name, with the document's number only when another has the same name."""
    if number and normalize(name) in shared:
        return f"{cell(name)} (document {number})"
    return cell(name)


def _results_section(result: Results, name: str) -> list[str]:
    lines = ["", f"## Results \u2014 {name}"]
    if result.template:
        lines += [f"Read by the lab template {result.template}, without a model.", ""]
    if result.notice:
        lines += [f"**Not complete: {result.notice}.** See Rejected, below.", ""]
    lines += _repeats(result)
    if result.notes:
        lines += ["**Also printed by the lab, word for word:**", ""]
        lines += [f"- Page {n['page']}, {_escaped(n['where'])}: {_escaped(n['text'])}"
                  for n in result.notes] + [""]
    rows = result.rows
    if not rows:
        return lines + ["No test results could be read." if result.notice
                        else "No test results found."]
    lines += ["| Test (as printed) | Value | Unit | Reference range "
              "| Lab flag | Page |",
              "|---|---|---|---|---|---|"]
    for row in rows:
        lines.append(
            f"| {cell(row.test_name)} | {cell(row.value)} "
            f"| {cell(_or(row.unit, NOT_PRINTED))} "
            f"| {cell(_or(row.reference_range, NOT_PRINTED))} "
            f"| {cell(_or(row.flag, NONE_PRINTED))} | {row.page} |")
    return lines


def _repeats(result: Results) -> list[str]:
    if not result.repeats:
        return []
    return [f"**The same results as {cell(result.repeats)}.**", ""]


def _escaped(text) -> str:
    """Printed text with the characters Markdown would act on made plain."""
    text = re.sub(r"([\\`*_\[\]])", r"\\\1", text)
    return re.sub(r"<(?=[A-Za-z/!?])", r"\\<", text)


def _quoted(paragraphs) -> list[str]:
    """Paragraphs as a Markdown quote that shows exactly the printed text."""
    lines, expected = [], None
    for text in paragraphs:
        text = _escaped(text)
        text = re.sub(r"^([#>+-])(?=\s|$|#)", r"\\\1", text)
        number = re.match(r"(\d+)([.)])(?=\s|$)", text)
        if number:  # Markdown counts by itself: let it only when it gets the same number
            if expected is not None and int(number[1]) != expected:
                text = f"{number[1]}\\{text[number.end(1):]}"
            expected = int(number[1]) + 1
        else:
            expected = None
        lines += [">", f"> {text}"] if lines else [f"> {text}"]
    return lines


FINDINGS_ELSEWHERE = "The findings are in the original report and are not reprinted here."


def _reading_section(result: Results, name: str, findings: bool) -> list[str]:
    reading = result.reading
    lines = ["", f"## Reading \u2014 {name}",
             f"Read by the template {result.template}, without a model.", ""]
    if result.notice:
        lines += [f"**Not complete: {result.notice}.** See Rejected, below.", ""]
    lines += _repeats(result)
    lines += [f"- Exam: {cell(reading.exam)}", f"- Date: {cell(reading.date_printed)}",
              f"- Physician: {cell(reading.physician)}",
              f"- Signed by: {cell(_or(reading.signed_by, NOT_PRINTED))}"]
    for role in ROLES:
        printed = [s for s in reading.sections if s.role == role]
        if role == "Findings" and printed and not findings:
            lines += ["", FINDINGS_ELSEWHERE]
            continue
        for s in printed:
            same = s.heading.upper() == role.upper()
            lines += ["", f"### {role}" + ("" if same else f" (printed as {cell(s.heading)})"), "",
                      *_quoted(s.paragraphs)]
        if not printed:
            flagged = any(f["what"].upper() == f"SECTION {role.upper()}" for f in reading.flagged)
            lines += ["", f"### {role}", "", NOT_READ if flagged else NOT_PRINTED]
    if reading.left_out:
        lines += ["", f"Printed but not copied: {', '.join(reading.left_out)}."]
    return lines


def _unfinished_warning(documents, unfinished) -> list[str]:
    if not unfinished:
        return []
    many = len(unfinished) > 1
    return [f"**This docket is not finished: {len(unfinished)} document{'s were' if many else ' was'} not read.**", "",
            *(f"- Document {n}, {_escaped(documents[n - 1].name)}: "
              f"{_escaped(documents[n - 1].status.removeprefix('Not transcribed: '))}"
              for n in unfinished), ""]


def _patients_warning(patients) -> list[str]:
    if not patients:
        return []
    return ["**More than one patient name is printed in these documents.** "
            "Check that they all belong to the same person:", "",
            *(f"- {_escaped(name)}: document{'s' * (len(numbers) > 1)} "
              f"{', '.join(map(str, numbers))}" for name, numbers in patients), ""]


def render(documents: list[DocumentRow], footer: Footer,
           visit_date: str | None = None,
           rejected: list[RejectedItem] = (),
           results: list[Results] = (), findings: bool = False,
           patients: list[tuple[str, list[int]]] = (),
           unfinished: list[int] = ()) -> str:
    """results: one Results for each transcribed document, in document order.
    findings: reprint the findings of imaging readings, not only the impression.
    patients: the names printed, each with its documents, when they do not
    look like one person's.
    unfinished: the numbers of the documents that another run may read."""
    shared = _shared_names(documents)
    title = f"# Visit docket — {visit_date}" if visit_date else "# Visit docket"
    lines = [
        title,
        "",
        "> Machine-transcribed from the documents listed below. Not interpreted.",
        "> Check every value against the original before relying on it.",
        "",
        *_unfinished_warning(documents, unfinished),
        *_patients_warning(patients),
        "## Documents",
        "| # | File | Patient (as printed) | Service date (as printed) "
        "| Origin (as printed) | Pages | Status |",
        "|---|------|----------------------|---------------------------"
        "|---------------------|-------|--------|",
    ]
    for number, doc in enumerate(documents, start=1):
        lines.append(
            f"| {number} | {cell(doc.name)} | {cell(doc.patient)} "
            f"| {cell(doc.service_date)} | {cell(doc.source)} "
            f"| {doc.pages} | {cell(doc.status)} |"
        )
    for result in results:
        name = _told_apart(result.name, result.document, shared)
        lines += (_reading_section(result, name, findings) if result.reading
                  else _results_section(result, name))
    lines += ["", "## Rejected"]
    if rejected:
        lines += ["| File | Page | What | Reason |", "|---|---|---|---|"]
        for item in rejected:
            lines.append(f"| {_told_apart(item.file, item.document, shared)} | {cell(item.page)} "
                         f"| {cell(item.what)} | {cell(item.reason)} |")
    else:
        lines.append("None.")
    lines += [
        "",
        "---",
        f"Tool v{footer.tool_version} · Model: {footer.model} "
        f"· Prompts: {footer.prompts} "
        + (f"· Templates: {footer.templates} " if footer.templates else "") +
        f"· Generated {footer.generated_at} (local time)",
        "",
        "| File | SHA-256 |",
        "|---|---|",
    ]
    for number, doc in enumerate(documents, start=1):
        lines.append(f"| {_told_apart(doc.name, number, shared)} | {doc.sha256} |")
    return "\n".join(lines) + "\n"


def write_docket(path: Path, text: str) -> None:
    """Write to a temporary file in the same folder, then rename into place,
    so an interrupted run never leaves a half-written docket."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".docket-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
