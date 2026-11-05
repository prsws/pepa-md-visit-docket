"""Write the docket as Markdown (spec section 10)."""
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

NOT_PRINTED = "(not printed)"
NONE_PRINTED = "(none printed)"

STATUS_TRANSCRIBED = "Transcribed"
STATUS_NO_TEXT_LAYER = "Not transcribed: no text layer (scanned)"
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


def cell(text) -> str:
    """Make any text safe inside one Markdown table cell."""
    text = " ".join(str(text).split())
    return text.replace("\\", "\\\\").replace("|", "\\|") or NOT_PRINTED


def _or(value, empty: str) -> str:
    """A field the lab did not print, spelled out."""
    if value is None or not str(value).strip():
        return empty
    return value


def _results_section(name: str, rows) -> list[str]:
    lines = ["", f"## Results \u2014 {cell(name)}"]
    if not rows:
        return lines + ["No test results found."]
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


def render(documents: list[DocumentRow], footer: Footer,
           visit_date: str | None = None,
           rejected: list[RejectedItem] = (),
           results: list = ()) -> str:
    """results: (file name, rows) for each document with status
    Transcribed, in document order."""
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
    for name, rows in results:
        lines += _results_section(name, rows)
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
