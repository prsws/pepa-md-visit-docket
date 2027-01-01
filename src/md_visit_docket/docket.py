"""Write the docket as Markdown (spec section 10)."""
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from md_visit_docket.templates.common import ROLES, Reading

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
    pages: int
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


def cell(text) -> str:
    """Make any text safe inside one Markdown table cell."""
    text = " ".join(str(text).split())
    return text.replace("\\", "\\\\").replace("|", "\\|") or NOT_PRINTED


def _or(value, empty: str) -> str:
    """A field the lab did not print, spelled out."""
    if value is None or not str(value).strip():
        return empty
    return value


def _results_section(result: Results) -> list[str]:
    lines = ["", f"## Results \u2014 {cell(result.name)}"]
    if result.template:
        lines += [f"Read by the lab template {result.template}, without a model.", ""]
    if result.notice:
        lines += [f"**Not complete: {result.notice}.** See Rejected, below.", ""]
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


def _quoted(paragraphs) -> list[str]:
    """Paragraphs as a Markdown quote that shows exactly the printed text."""
    lines, expected = [], None
    for text in paragraphs:
        text = re.sub(r"([\\`*_\[\]])", r"\\\1", text)
        text = re.sub(r"<(?=[A-Za-z/!?])", r"\\<", text)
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


def _reading_section(result: Results, findings: bool) -> list[str]:
    reading = result.reading
    lines = ["", f"## Reading \u2014 {cell(result.name)}",
             f"Read by the template {result.template}, without a model.", ""]
    if result.notice:
        lines += [f"**Not complete: {result.notice}.** See Rejected, below.", ""]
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


def render(documents: list[DocumentRow], footer: Footer,
           visit_date: str | None = None,
           rejected: list[RejectedItem] = (),
           results: list[Results] = (), findings: bool = False) -> str:
    """results: one Results for each transcribed document, in document order.
    findings: reprint the findings of imaging readings, not only the impression."""
    title = f"# Visit docket — {visit_date}" if visit_date else "# Visit docket"
    lines = [
        title,
        "",
        "> Machine-transcribed from the documents listed below. Not interpreted.",
        "> Check every value against the original before relying on it.",
        "",
        "## Documents",
        "| # | File | Patient (as printed) | Service date (as printed) "
        "| Source (as printed) | Pages | Status |",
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
        lines += _reading_section(result, findings) if result.reading else _results_section(result)
    lines += ["", "## Rejected"]
    if rejected:
        lines += ["| File | Page | What | Reason |", "|---|---|---|---|"]
        for item in rejected:
            lines.append(f"| {cell(item.file)} | {cell(item.page)} "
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
    for doc in documents:
        lines.append(f"| {cell(doc.name)} | {doc.sha256} |")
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
