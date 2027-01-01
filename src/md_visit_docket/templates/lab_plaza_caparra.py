"""Template for one lab: Laboratorio Clínico Plaza Caparra. Fixed rules, no model, no guessing.

read(path) returns a Report: the lab, the patient, the order date and the rows
(name, value, unit, range), copied as printed. It raises NotThisLab when the lab's name is not
there, and NotReadable when the file is a scan, the layout is different, or there
is no single order date or more than one patient. Either way it gives no rows.

A line that looks like a test but cannot be read safely is left out of the rows
and put in `flagged`, with its page and the reason. Whoever shows the rows must
show that too, or the list looks complete when it is not. So is a whole page that
is not in this layout, or that repeats another. Lines that are not tests are kept
in `other`; those this template does not know, such as a comment about the sample,
are in `notes` too, to be shown.
"""
import re
import unicodedata
from datetime import date
from decimal import Decimal

from md_visit_docket.templates.common import (
    AMOUNT,
    NUMBER,
    UNITS,
    WORDS,
    NotReadable,
    NotThisLab,
    Report,
    Unsafe,
    leaders,
    plain,
    same_person,
    squash,
    text_lines,
)

ID = "lab-plaza-caparra-v2"  # shown in the docket; changed rules get a new id
LAB = "Laboratorio Clínico Plaza Caparra"
LAB_PRINTED = re.compile(r"Laboratorio\s+Cl[ií]nico\s+Plaza\s+Caparra(?:,?\s+Inc\b\.?)?", re.I)
DATE_LABEL = "Ordered On"  # when the lab entered the order; the page does not say when the sample was taken
GUIDES = {"DIABETIC", "PREDIABETES", "NORMAL VALUE"}  # printed with dots like a test, but only a guide

HEADINGS = re.compile(r"\bTEST\b.*\bUNITS\b.*\bRESULTS\b.*\bNORMAL\s+RANGE\b")
FOOTER = re.compile(r"\s*TEST\s+PERFORMED\s+BY\b")
# The patient's name has no label: it begins the line under "Ordered On".
PATIENT = re.compile(r"\s*([^\W\d_][^\d,]*,\s?[^\W\d_][^\d,]*?)(?=\s{2,}|\s*$)")

# Lines that are not tests and that the docket need not show. Anything else is a note.
SECTION = (r"(?:CHEMISTRY|HEMATOLOGY|(?:AUTOMATED )?DIFFERENTIAL|(?:CHEMISTRY )?LIPID PANEL|THYROID|URINALYSIS"
           r"|URINE ANALYSIS|MICROSCOPIC(?: ANALYSIS)?|SEROLOGY|COAGULATION|QUIMICA SANGUINEA|HEMATOLOGIA)")
ANALYZER = r"(?:BY )?(?:DIMENSION|MINDRAY|SIEMENS)(?: EXL)?[ -]?\d*"
FAMILIAR = re.compile(
    rf"{SECTION}(?: {ANALYZER})?|(?:HEMATOLOGY )?ERYTHROCYTE SEDIMENTATION RATE|WESTERGREN METHOD"
    r"|BY [A-Z]+(?: INHIBITION)? IMMUNOASSAY(?: METHOD| \(THIRD GENERATION \(?TSH\)*)?"
    r"|REFERENCE RANGE FOR SUGGESTED DIAGNOSIS"
    r"|EAG REFERS TO YOUR AVERAGE BLOOD GLUCOSE LEVELS FOR THE PAST \d+ TO \d+ DAYS\.?"
    # the lab's general guide to kidney stages
    r"|ALBUMINURIA CATEGORIES IN CKD, ALBUMININ/CREATININE RATIO \(ACR\)|STAGE ACR|A\d \(NORMAL OR MILD\) < ?\d+ NORMAL"
    r"|A\d \(MODERATE\) \d+ ?- ?\d+ MICROALBUMINURIA|A\d \(SEVERE\) > ?\d+ MACROALBUMINURIA")
FAMILIAR_BELOW = re.compile(r"TEST [A-Z]+ BY\b.*|PRINTED\b.*|ORIGINAL")
# Above the table there are addresses and numbers, so only these words are looked for and shown.
STATE = re.compile(r"\b(?:PRELIMINARY|PARTIAL|PENDING|CORRECTED|AMENDED|REVISED|CANCELL?ED|PRELIMINAR|PARCIAL"
                   r"|PENDIENTE|CORREGIDO|ENMENDADO|REVISADO|CANCELADO)\b")
DAY = re.compile(r"\b([A-Z]{3})\s*(\d{1,2})\s*,\s*(\d{4})\b", re.I)
MONTHS = {m: n for names in ("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC",
                             "ENE FEB MAR ABR MAY JUN JUL AGO SEP OCT NOV DIC")
          for n, m in enumerate(names.split(), 1)}

MARK = re.compile(r"(?P<below>\*\s*\[\s*\])|(?P<inside>\[\s*\*\s*\])|(?P<above>\[\s*\]\s*\*)"
                  r"|(?P<empty>\[\s*\])")
UNIT = re.compile(r"\S*[/%^]\S*(?: [A-Z]\S*)?|X \d+\^\d+|PER [HL]PF|FL|PG|SEC|SECS|SECONDS|RATIO|INDEX", re.I)
DASHED = re.compile(rf"({NUMBER})\s*-\s*({NUMBER})(?: (?P<unit>\S*[/%]\S*))?")  # "5.0 - 8.0", "0-5 /HPF"
RESULT_WORDS = sorted({
    *WORDS, "ABSENT", "PRESENT", "SMALL", "LARGE", "LIGHT YELLOW", "DARK YELLOW", "PALE YELLOW", "COLORLESS",
    "ORANGE", "RED", "BROWN", "SLIGHTLY HAZY", "NONE OBSERVED", "NOT SEEN", "NONREACTIVE", "INDETERMINATE",
    "EQUIVOCAL", "BORDERLINE", "TNTC", "AUSENTE", "PRESENTE", "ESCASOS", "NO REACTIVO", "REACTIVO"},
    key=len, reverse=True)
ENTRY = re.compile(rf"{AMOUNT}|(?:{'|'.join(map(re.escape, RESULT_WORDS))})", re.I)
COLUMNS_ONLY = re.compile(rf"[A-Z].*\s{{2,}}{AMOUNT}\s{{2,}}{AMOUNT}\s{{2,}}{AMOUNT}\s*", re.I)


# ---------------------------------------------------------------- the asterisk check

INF = Decimal("Infinity")


def number(s):
    s = s.lstrip("<>=")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
        s = s.replace(",", "")
    return Decimal(s.replace(",", "."))


def span(s):
    """The numbers an entry can stand for: (from, from is included, to, to is included), or None for words."""
    m = DASHED.fullmatch(s)
    if m:
        a, b = span(m[1]), span(m[2])
        return (a[0], True, b[2], True) if a and b else None
    if not re.fullmatch(NUMBER, s) or s.count(",") + s.count(".") > 1 and not re.fullmatch(r"[\d,]+\.\d+", s):
        return None
    n = number(s)
    if s[0] == "<":
        return -INF, True, n, s[1] == "="
    if s[0] == ">":
        return n, s[1] == "=", INF, True
    return n, True, n, True


def meet(a, b):
    low, high = max(a[0], b[0]), min(a[2], b[2])
    if low != high:
        return low < high
    return all(s[1] for s in (a, b) if s[0] == low) and all(s[3] for s in (a, b) if s[2] == low)


def check_mark(mark, value, low, high):
    """Raise Unsafe if the lab's own asterisk contradicts the value and range as read."""
    if value.upper() == low.upper() and not high and span(low) is None:
        if mark != "inside":
            raise Unsafe("asterisk disagrees with the range")
        return
    v, lo, hi = span(value), span(low), span(high)
    if high and lo and hi:
        rng = (lo[0], True, hi[2], True)
    elif low and not high and lo:
        rng = lo
    else:
        return  # a range in words, or none: nothing to compare
    if v is None:
        raise Unsafe("result is not a number but its range is")
    zone = {"below": (-INF, True, rng[0], not rng[1]), "inside": rng, "above": (rng[2], not rng[3], INF, True)}[mark]
    nowhere = zone[0] == zone[2] and zone[0].is_infinite()  # nothing is above ">40"
    if nowhere or not meet(v, zone):
        raise Unsafe("asterisk disagrees with the range")


# ---------------------------------------------------------------- one line

def split_tail(tail):
    """'  7.20  [ * ]   4.80   10.80' -> mark, value, low, high."""
    m = MARK.search(tail)
    if m:
        mark, value, rng = m.lastgroup, tail[:m.start()].strip(), tail[m.end():].strip()
    else:
        mark = None
        value, _, rng = tail.strip().partition("  ")
    if re.search(r"[\[\]*]", value + rng):
        raise Unsafe("brackets or asterisk not as expected")
    parts = [p for p in re.split(r"\s{2,}", rng.strip()) if p]
    if len(parts) == 1:
        two = re.fullmatch(rf"({NUMBER})\s+({NUMBER})", parts[0])
        parts = list(two.groups()) if two else parts
    if not value:
        raise Unsafe("no result")
    if not ENTRY.fullmatch(value):
        raise Unsafe("result not recognized")
    dashed = len(parts) == 1 and DASHED.fullmatch(parts[0])  # one entry, copied whole as printed
    if len(parts) > 2 or not (dashed or all(ENTRY.fullmatch(p) for p in parts)):
        raise Unsafe("range not recognized")
    if len(parts) == 1 and re.fullmatch(r"[\d.,]+", parts[0]):
        raise Unsafe("range has only one number")
    if mark == "empty" and parts:
        raise Unsafe("brackets or asterisk not as expected")
    if not mark and not parts and value[0] in "<>":
        raise Unsafe("could be a guide line, not a result")
    low, high = (parts + ["", ""])[:2]
    a, b = span(low) if low else None, span(high) if high else None
    if a and a[0] > (b or a)[2]:
        raise Unsafe("range is upside down")
    if mark and mark != "empty":  # empty brackets go with no range, so there is nothing to compare
        check_mark(mark, value, low, high)
    return value, low, high


def split_name(text, marks, column):
    """The part before the result -> name, unit."""
    middles = [text[a.end():b.start()].strip() for a, b in zip(marks, marks[1:])]
    if middles:
        # The unit is the last piece. Any piece before it is a name with two dots of its own.
        if not UNIT.fullmatch(middles[-1]):
            raise Unsafe("unit not recognized")
        if any(UNIT.fullmatch(m) for m in middles[:-1]) or any(m.group().strip() != ".." for m in marks[:-2]):
            raise Unsafe("name and unit cannot be told apart")
        return text[:marks[-2].start()], middles[-1]
    name = text[:marks[0].start()].rstrip()
    if column and len(name) > column and UNIT.fullmatch(name[column:]):
        return name[:column], name[column:]  # a long name that ran into its unit
    ends = [u for u in UNITS if name.upper().endswith(u)]
    if ends and name[:-len(ends[0])].endswith(" "):
        return name[:-len(ends[0])], name[-len(ends[0]):]
    if ends or name.endswith("%"):
        raise Unsafe("name and unit cannot be told apart")
    return name, ""


def unit_column(lines):
    """Where units start on this page, from the lines that show it plainly. 0 if they do not agree."""
    starts = []
    for text in lines:
        marks = leaders(text)
        if len(marks) == 2 and UNIT.fullmatch(text[marks[0].end():marks[1].start()].strip()):
            starts.append(marks[0].end())
    best = max(set(starts), key=starts.count, default=0)
    return best if starts.count(best) >= 3 and starts.count(best) > len(starts) / 2 else 0


def split_line(text, marks, column):
    name, unit = split_name(text, marks, column)
    if not re.search(r"[^\W\d_]", name):
        raise Unsafe("no test name")
    value, low, high = split_tail(text[marks[-1].end():])
    if value.isdigit() and marks[-1].group().endswith("."):
        raise Unsafe("result touches the dots")  # "....45" could be 45 or .45
    ranged = DASHED.fullmatch(low)
    if ranged and ranged["unit"] and unit and plain(ranged["unit"]) != plain(unit).replace("PER ", "/"):
        raise Unsafe("range is in another unit")
    return dict(test_name=squash(name), value=value, unit=squash(unit), low=low, high=high)


# ---------------------------------------------------------------- the report

def order_dates(lines):
    """The dates printed on the line right under "Ordered On", and nowhere else on the page: {date: as printed}."""
    found = {}
    for label, below in zip(lines, lines[1:]):
        if DATE_LABEL.upper() in plain(label):
            for m in DAY.finditer(squash(below)):
                try:
                    found[date(int(m[3]), MONTHS[m[1].upper()], int(m[2]))] = m[0]
                except (KeyError, ValueError):
                    raise NotReadable(f"the date under '{DATE_LABEL}' is not a real date") from None
    return found


def patient_name(lines):
    for label, below in zip(lines, lines[1:]):
        m = PATIENT.match(below) if DATE_LABEL.upper() in plain(label) else None
        if m:
            return squash(m[1])
    return ""


def printed_name(lines):
    found = (LAB_PRINTED.search(unicodedata.normalize("NFC", text)) for text in lines)
    return next((squash(m[0]) for m in found if m), LAB)


def test_marks(text):
    """The leader dots, if the line has a name in front of them."""
    marks = leaders(text)
    return marks if marks and text[:marks[0].start()].strip() else []


def looks_like_a_test(text):
    return bool(MARK.search(text) or re.search(r"\w\s*\.{3,}", text) or COLUMNS_ONLY.fullmatch(text))


def read(path):
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        count = len(pdf.pages)
    pages = {n: [] for n in range(1, count + 1)}
    for n, text in text_lines(path):
        pages[n].append(text)
    if not any(pages.values()):
        raise NotReadable("no text in the file: it may be a scan")

    named = {n for n, lines in pages.items() if any(plain(LAB) in plain(t) for t in lines)}
    headed = {n: next((i for i, t in enumerate(lines) if HEADINGS.search(plain(t))), None)
              for n, lines in pages.items()}
    if not named:
        raise NotThisLab(f"the lab's name was not found: not a {LAB} report")
    ours = [n for n in sorted(named) if headed[n] is not None]
    if not ours:
        raise NotReadable("the column headings were not found: the layout is different")
    dates = [order_dates(pages[n]) for n in ours]
    if any(len(d) != 1 for d in dates) or len(set().union(*dates)) != 1:
        raise NotReadable(f"no single date under '{DATE_LABEL}'")

    (day, printed), = dates[0].items()
    report = Report(ID, printed_name(pages[ours[0]]), day.isoformat(), printed, DATE_LABEL)
    names = {n: patient_name(pages[n]) for n in ours}
    report.patient = next(filter(None, names.values()), "")
    if any(name and not same_person(name, report.patient) for name in names.values()):
        raise NotReadable("more than one patient's name in the file")

    def flag(page, reason, text=""):
        report.flagged.append(dict(page=str(page), reason=reason, printed_line=text))

    def note(page, where, text):
        report.notes.append(dict(page=str(page), where=where, text=squash(text)))

    seen = {}  # page: its tests, to notice a page that is there twice
    for n, lines in pages.items():
        if not lines:
            flag(n, "no text on this page: it may be a scan")
            continue
        twin = next((m for m in range(1, n) if pages[m] == lines), None)
        if twin:
            flag(n, f"the same page as page {twin}")
            continue
        if n not in ours:
            flag(n, "this page is not in the layout of this lab's results")
        elif report.patient and not names[n]:
            flag(n, "the patient's name was not found on this page")
        for text in lines[:headed[n]] if n in ours else []:
            for m in STATE.finditer(plain(text)):
                note(n, "at the top of the page", m[0])
        start, last = len(report.rows), ""
        top = headed[n] if n in ours else len(lines)
        end = next((i for i in range(top, len(lines)) if FOOTER.match(plain(lines[i]))), len(lines))
        column = unit_column(lines[top + 1:end])
        for i, text in enumerate(lines):
            if not top < i < end:
                if i != top and looks_like_a_test(text):
                    flag(n, "outside the table of results", text)
                    continue
                report.other.append((n, text))
                if i >= end and re.search(r"[^\W_]", text) and not FAMILIAR_BELOW.fullmatch(plain(text)):
                    note(n, "below the results", text)
                continue
            marks = test_marks(text)
            if not marks:
                if looks_like_a_test(text):
                    flag(n, "no dots after the name", text)
                    last = "a line that was not read"
                else:
                    report.other.append((n, text))
                    if re.search(r"[^\W_]", text) and not FAMILIAR.fullmatch(plain(text)):
                        note(n, f"after {last}" if last else "before the first test", text)
            elif plain(text[:marks[0].start()]) in GUIDES and not re.search(r"[\[\]*]", text):
                report.other.append((n, text))
            else:
                try:
                    row = split_line(text, marks, column)
                    report.rows.append({**row, "page": str(n), "printed_line": text})
                    last = row["test_name"]
                except Unsafe as e:
                    flag(n, str(e), text)
                    last = "a line that was not read"
        seen[n] = [[r[f] for f in ("test_name", "value", "unit", "low", "high")] for r in report.rows[start:]]
        twin = next((m for m in seen if m < n and seen[m] == seen[n] != []), None)
        if twin:
            del report.rows[start:]
            flag(n, f"the same results as page {twin}")
    if not report.rows and not report.flagged:
        raise NotReadable("no tests were found")
    return report
