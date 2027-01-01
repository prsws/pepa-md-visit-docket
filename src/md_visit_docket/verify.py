"""The word-for-word check (spec section 7).

Both sides are normalized the same way: Unicode NFC, runs of whitespace
collapsed to one space, dash variants treated as one character, and dot
leaders (a run of two or more full stops, as in "GLUCOSE.......") treated as
spacing. Nothing else is normalized: case, decimal separators, < and >, and
spelling must match exactly. A single full stop is never touched, so "5.8"
stays "5.8".
"""
import itertools
import re
import unicodedata

from md_visit_docket.codes import Coded, reason

# hyphen-minus, hyphen, non-breaking hyphen, figure dash, en dash, em dash,
# minus sign
_DASHES = re.compile("[-\u2010\u2011\u2012\u2013\u2014\u2212]")
_SPACES = re.compile(r"\s+")
# a dot leader: two or more full stops in a row
_LEADERS = re.compile(r"\.{2,}")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _DASHES.sub("-", text)
    text = _LEADERS.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def on_page(value: str | None, page_text: str) -> bool:
    """True when the value, normalized, appears in the page text, normalized.
    An empty value is never found."""
    if value is None:
        return False
    wanted = normalize(value)
    return bool(wanted) and wanted in normalize(page_text)


def _token(wanted: str, line: str) -> bool:
    """The text appears in the line as whole words: nothing but whitespace
    or the line's ends on either side. So "1" is not found in "104"."""
    pattern = r"(?<!\S)" + re.escape(wanted) + r"(?!\S)"
    return re.search(pattern, line) is not None


def _given(value: str | None) -> str | None:
    """A field the model left out: None, or text that is only whitespace."""
    if value is None or not normalize(value):
        return None
    return value


# ---------------------------------------------------------------- the patient
# Another name on the page, such as the doctor's, is printed there too. Only
# what is printed beside a name says whose it is.

_PATIENT = (r"(?:patient(?:'?s)?(?:\s+(?:full\s+)?name)?|name\s+of\s+(?:the\s+)?patient"
            r"|(?:nombre\s+(?:del?\s+)?)?paciente)")
_PATIENT_BEFORE = re.compile(rf"(?:^|\s{{2,}}|[|:;,.)])\s*{_PATIENT}[\s:.|-]*[\s:.|]$", re.IGNORECASE)
# The next column must be a title too, or the name is beside this one and not
# under it. The text of a barcode may come between the two.
_PATIENT_TITLE = re.compile(
    rf"(?:(?<=\s\s)|^|(?<=^\s)){_PATIENT}\s*(?::?\s*$|\s{{2,}}"
    r"(?:(?=\S*[\d*])\S+\s{2,})?(?=(?:patient|paciente|birth|born|d\.?o\.?b|sex|gender|age|date"
    r"|id\b|mrn|record|number|phone|room|physician|doctor|fecha|nacimiento|edad|g[eé]nero|n[uú]m"
    r"|m[eé]dico|tel)))", re.IGNORECASE)
_NOT_A_NAME = re.compile(r"\d|\b(?:patient|paciente|name|nombre|number|n[uú]mero|id|sexo?|date|birthdate|fecha)\b",
                         re.IGNORECASE)
_NAME_ENDS = re.compile(r"\s*$|\s{2,}|\s*[|;:(]|\s+[^\W\d_]+\s?:")


def labeled_as_patient(name: str, page_text: str) -> bool:
    """True when the name is printed right after a word such as "Patient" or
    "Paciente", or right under one that is a column title, and is not cut short."""
    lines = [unicodedata.normalize("NFC", l).expandtabs() for l in page_text.splitlines() if l.strip()]
    words = r"\s+".join(re.escape(w) for w in unicodedata.normalize("NFC", name).split())
    if not words or _NOT_A_NAME.search(name):
        return False
    for above, line in zip(["", *lines], lines):
        for found in re.finditer(rf"(?<![^\s:.|]){words}", line):
            if not _NAME_ENDS.match(line, found.end()):
                continue
            if _PATIENT_BEFORE.search(line[:found.start()]):
                return True
            if any(abs(title.start() - found.start()) <= 2 for title in _PATIENT_TITLE.finditer(above)):
                return True
    return False


# ---------------------------------------------------------------- lab rows
# A printed line is cut into columns: a dot leader or three spaces or more is
# a gap, kept as a tab. What each item is matters, not only that it is there.

_GAP = re.compile(r"\s*(?:\.{2,}|\s{3,}|\t)\s*")
_GRAPHIC = re.compile(r"\*?\s*\[[\s*]*\]\s*\*?")  # [ * ], *[ ] or [ ]*
_SEPARATORS = " \t-:|.,;()_"
_ONLY_A_UNIT = re.compile(r"%|(?!N/A$)[^\W\d_]*/[^\W\d_]+", re.IGNORECASE)
_TWO_NUMBERS = re.compile(r"\d\s+[<>]?\d")


def _columns(line: str) -> str:
    line = _DASHES.sub("-", unicodedata.normalize("NFC", line)).strip()
    line = re.sub(r"\t+", "\t", _GAP.sub("\t", line))
    return re.sub(r"[^\S\t]+", " ", line).strip()


def _spots(given: str, line: str, across: bool) -> list[tuple[int, int]]:
    """Where the text is, as whole words. across: it may run over a gap, as a
    range printed in two columns does. A name that did could hide a result."""
    between = "[ \t]" if across else " "
    words = between.join(re.escape(w) for w in normalize(given).split())
    return [m.span() for m in re.finditer(rf"(?<!\S){words}(?!\S)", line)]


def _left_over(line: str, spans) -> str:
    """What is printed on the line and is in none of the spans."""
    for start, end in spans:
        line = line[:start] + "\0" * (end - start) + line[end:]
    line = _GRAPHIC.sub(" ", line.replace("\0", "\t"))
    return " ".join(w for w in line.split() if w.strip(_SEPARATORS))


def _wrong_kind(row) -> Coded | None:
    """A field that cannot be what the model says it is."""
    unit, flag = normalize(row.unit or ""), normalize(row.flag or "")
    if _TWO_NUMBERS.search(normalize(row.value)):
        return reason("value_many_numbers", given=row.value)
    if _ONLY_A_UNIT.fullmatch(normalize(row.value)):
        return reason("value_is_a_unit", given=row.value)
    if unit and not re.search(r"[^\W\d_]|[%^]", unit):
        return reason("unit_is_not_one", given=row.unit)
    if re.search(r"[\d/%]", flag):
        return reason("flag_is_not_one", given=row.flag)
    return None


def _mismatch(row, line: str) -> Coded | None:
    """None when the row accounts for everything on the line: each field in a
    place of its own, the name first and the value before the range."""
    name = _spots(row.test_name, line, across=False)
    optional = [_spots(field, line, across) if _given(field) else [None]
                for field, across in ((row.reference_range, True), (row.unit, False), (row.flag, False))]
    left = None
    for n, v, r, *others in itertools.product(name, _spots(row.value, line, across=False), *optional):
        spans = sorted(s for s in (n, v, r, *others) if s)
        if spans[0] != n or (r and r < v) or any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
            continue
        rest = _left_over(line, spans)
        if not rest:
            return None
        left = rest if left is None or len(rest) < len(left) else left
    if left is None:
        return reason("value_elsewhere", given=row.value, test=row.test_name)
    return reason("line_not_all_copied", test=row.test_name, left=left)


def find_row(row, lines: list[str], taken=()) -> tuple[int | None, Coded | None]:
    """The line of the page this lab row was copied from, and None; or the
    reason it is rejected (spec section 7), with the line it seems to be about,
    if any. taken: lines that earlier rows were copied from.

    The test name, the value, and the unit, range and flag when given must be
    on one line, as whole words, and nothing else may be printed on it."""
    name = _given(row.test_name)
    value = _given(row.value)
    if name is None:
        return None, reason("test_name_missing")
    plain = [normalize(line) for line in lines]
    found = [i for i, l in enumerate(plain) if _token(normalize(name), l)]
    free = [i for i in found if i not in taken]
    about = free[0] if free else None
    if value is None:
        return about, reason("value_missing", test=row.test_name)
    if not found:
        return None, reason("test_name_not_on_page", test=row.test_name)
    for code, field in (("value_not_on_line", value), ("unit_not_on_line", row.unit),
                        ("range_not_on_line", row.reference_range),
                        ("flag_not_on_line", row.flag)):
        given = _given(field)
        if given is None:
            continue
        found = [i for i in found if _token(normalize(given), plain[i])]
        if not found:
            return about, reason(code, given=given, test=row.test_name)
        about = next((i for i in found if i not in taken), about)
    wrong = _wrong_kind(row)
    if wrong:
        return about, wrong
    free = [i for i in found if i not in taken]
    if not free:
        return None, reason("line_already_copied", test=row.test_name)
    reasons = []
    for i in free:
        mismatch = _mismatch(row, _columns(lines[i]))
        if mismatch is None:
            return i, None
        reasons.append(mismatch)
    return free[0], reasons[0]


def check_row(row, page_text: str) -> Coded | None:
    """None when the lab row is on the page as required; otherwise the reason."""
    return find_row(row, page_text.splitlines())[1]


_DATE = re.compile(r"\b\d{1,4}[/-]\d{1,2}[/-]\d{1,4}\b")
_PHONE = re.compile(r"\(?\b\d{3}\)?[ -]?\d{3}-\d{4}\b|\b\d{5}-\d{4}\b")  # or a ZIP code
_NUMBER = r"\d+(?:[.,]\d+)?"
_RANGE = re.compile(rf"(?<!\S)({_NUMBER})\s*-\s*({_NUMBER})(?!\S)")
_LIMIT = re.compile(rf"(?<!\S)[<>]=?\s*{_NUMBER}(?!\S)")
_PLAIN = re.compile(rf"(?<!\S)[<>]?{_NUMBER}(?!\S)")
_UNIT = re.compile(r"(?<!\S)(?:%|[^\W\d_][\w.^]*/[\w.^]+|[xX] ?10\S+)(?!\S)")


def _looks_like_a_test(line: str) -> bool:
    """A name, a number, and a unit or a range. Addresses, telephones and
    dates are not tests."""
    if not re.match(r"[^\W\d_]", line) or _DATE.search(line) or _PHONE.search(line):
        return False
    numbers = len(_PLAIN.findall(line))
    columns = "\t" in line
    ranges = [m for m in _RANGE.finditer(line)
              if float(m[1].replace(",", ".")) < float(m[2].replace(",", "."))]
    if ranges:
        return len(_PLAIN.findall(_RANGE.sub(" ", line))) > 0
    return (numbers >= 3 and columns) or (numbers > 0 and bool(_UNIT.search(line))) \
        or (numbers > 1 and bool(_LIMIT.search(line)))


def lines_left_out(lines: list[str], taken) -> list[int]:
    """Lines that may be tests no row was copied from: any that looks like
    one, and any with columns between two lines that were copied."""
    first, last = (min(taken), max(taken)) if taken else (0, 0)
    return [i for i, line in enumerate(map(_columns, lines))
            if i not in taken and (_looks_like_a_test(line)
                                   or (first < i < last and "\t" in line))]
