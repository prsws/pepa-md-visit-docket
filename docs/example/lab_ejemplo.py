"""Template for one invented lab: Laboratorio Ejemplo. Fixed rules, no model."""
import re
from datetime import date

from md_visit_docket.codes import reason
from md_visit_docket.templates.common import (
    NUMBER, NotReadable, NotThisLab, Report, Unsafe, plain, same_person, squash, text_lines)

ID = "lab-ejemplo-v1"  # shown in the docket; changed rules get a new id
LAB = "Laboratorio Ejemplo"
DATE_LABEL = "Fecha de toma"
HEADINGS = ["PRUEBA", "RESULTADO", "UNIDAD", "REFERENCIA"]
LAST_LINE = "FIN DEL INFORME"
FAMILIAR = {"QUIMICA", "HEMATOLOGIA"}  # section headings: known, and not shown
STATE = re.compile(r"\b(?:PRELIMINAR|PENDIENTE|CORREGIDO)\b")

PATIENT = re.compile(r"\s*Paciente:\s*(\S.*?)(?=\s{2,}|\s*$)")
DATE = re.compile(rf"{DATE_LABEL}:\s*((\d\d)/(\d\d)/(\d{{4}}))(?!\S)")
VALUE = re.compile(rf"{NUMBER}|Negativo|Positivo")
UNIT = re.compile(r"mg/dL|g/dL|U/L|%")
RANGE = re.compile(rf"(?:{NUMBER}) - (?:{NUMBER})|[<>]\d+(?:\.\d+)?|Negativo")


def pieces(text):
    """The parts of a line that have a wide gap between them."""
    return re.split(r"\s{2,}", text.strip())


def split_line(text):
    parts = pieces(text)
    if len(parts) != 4:  # a column is empty, or there is one too many
        raise Unsafe(reason("line_other_columns"))
    name, value, unit, printed_range = parts
    if not re.search(r"[^\W\d_]", name):
        raise Unsafe(reason("test_name_missing"))
    if not VALUE.fullmatch(value):
        raise Unsafe(reason("line_value_unknown"))
    if not UNIT.fullmatch(unit):
        raise Unsafe(reason("line_unit_unknown"))
    if not RANGE.fullmatch(printed_range):
        raise Unsafe(reason("line_range_unknown"))
    return dict(test_name=squash(name), value=value, unit=unit, low=printed_range, high="")


def single_date(lines):
    found = {m[1]: m for text in lines for m in DATE.finditer(text)}
    if len(found) != 1:
        raise NotReadable(reason("report_no_single_date", label=DATE_LABEL))
    (printed, m), = found.items()
    try:
        return date(int(m[4]), int(m[3]), int(m[2])), printed  # day/month/year
    except ValueError:
        raise NotReadable(reason("report_date_not_real", label=DATE_LABEL)) from None


def patient_name(lines):
    return next((squash(m[1]) for m in map(PATIENT.match, lines) if m), "")


def read(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        pages = {n: [] for n in range(1, len(pdf.pages) + 1)}
    for n, text in text_lines(path):
        pages[n].append(text)

    # 1. Is it from this lab? If not, another template may try.
    named = [n for n, lines in pages.items() if any(plain(t) == plain(LAB) for t in lines)]
    if not named:
        raise NotThisLab(f"not a {LAB} report")

    # 2. Is it the layout these rules were written for? If not, nothing is read.
    top = {n: next((i for i, t in enumerate(pages[n]) if [plain(p) for p in pieces(t)] == HEADINGS), None) for n in named}
    ours = [n for n in named if top[n] is not None]
    if not ours:
        raise NotReadable(reason("report_other_layout"))
    dates = {single_date(pages[n]) for n in ours}
    if len(dates) != 1:
        raise NotReadable(reason("report_no_single_date", label=DATE_LABEL))
    (day, printed), = dates
    names = {n: patient_name(pages[n]) for n in ours}
    patient = next(filter(None, names.values()), "")
    if any(name and not same_person(name, patient) for name in names.values()):
        raise NotReadable(reason("report_many_patients"))
    report = Report(ID, LAB, day.isoformat(), printed, DATE_LABEL, patient=patient)

    def flag(page, why, text=""):
        report.flagged.append(dict(page=str(page), reason=why, printed_line=text))

    def note(page, where, text):
        report.notes.append(dict(page=str(page), where=where, text=squash(text)))

    # 3. Every line goes to one place: a row, flagged, or other.
    for n, lines in pages.items():
        if not lines:
            flag(n, reason("page_no_text"))
            continue
        twin = next((m for m in range(1, n) if pages[m] == lines), None)
        if twin:
            flag(n, reason("page_repeated", page=twin))
            continue
        if n not in ours:
            flag(n, reason("page_other_layout"))
            report.other += [(n, text) for text in lines]
            continue
        if patient and not names[n]:
            flag(n, reason("page_no_patient"))
        end = next((i for i, t in enumerate(lines) if plain(t) == LAST_LINE), len(lines))
        last = ""
        for i, text in enumerate(lines):
            parts = pieces(text)
            if not top[n] < i < end:
                if len(parts) > 1 and VALUE.fullmatch(parts[1]):
                    flag(n, reason("line_outside_table"), text)
                    continue
                report.other.append((n, text))
                for m in STATE.finditer(plain(text)) if i < top[n] else ():
                    note(n, "at the top of the page", m[0])
                if i > end:
                    note(n, "below the results", text)
            elif len(parts) == 1:  # a heading or a comment
                report.other.append((n, text))
                if plain(text) not in FAMILIAR:
                    note(n, f"after {last}" if last else "before the first test", text)
            else:
                try:
                    row = split_line(text)
                    report.rows.append({**row, "page": str(n), "printed_line": text})
                    last = row["test_name"]
                except Unsafe as e:
                    flag(n, e.reason, text)
                    last = "a line that was not read"
    if not report.rows and not report.flagged:
        raise NotReadable(reason("report_no_tests"))
    return report
