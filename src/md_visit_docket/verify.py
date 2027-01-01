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


def _wrong_kind(row) -> str | None:
    """A field that cannot be what the model says it is."""
    unit, flag = normalize(row.unit or ""), normalize(row.flag or "")
    if _TWO_NUMBERS.search(normalize(row.value)):
        return f'value "{row.value}" is more than one number'
    if _ONLY_A_UNIT.fullmatch(normalize(row.value)):
        return f'value "{row.value}" is a unit'
    if unit and not re.search(r"[^\W\d_]|[%^]", unit):
        return f'unit "{row.unit}" is not a unit'
    if re.search(r"[\d/%]", flag):
        return f'flag "{row.flag}" is not a flag'
    return None


def _mismatch(row, line: str) -> str | None:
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
        return f'value "{row.value}" is not where the result of "{row.test_name}" is printed'
    return f'also printed on the line of "{row.test_name}" and not copied: "{left}"'


def find_row(row, lines: list[str], taken=()) -> tuple[int | None, str | None]:
    """The line of the page this lab row was copied from, and None; or the
    reason it is rejected (spec section 7), with the line it seems to be about,
    if any. taken: lines that earlier rows were copied from.

    The test name, the value, and the unit, range and flag when given must be
    on one line, as whole words, and nothing else may be printed on it."""
    name = _given(row.test_name)
    value = _given(row.value)
    if name is None:
        return None, "no test name"
    plain = [normalize(line) for line in lines]
    found = [i for i, l in enumerate(plain) if _token(normalize(name), l)]
    free = [i for i in found if i not in taken]
    about = free[0] if free else None
    if value is None:
        return about, f'no value for "{row.test_name}"'
    if not found:
        return None, f'test name "{row.test_name}" not found on the page'
    for label, field in (("value", value), ("unit", row.unit),
                         ("reference range", row.reference_range),
                         ("flag", row.flag)):
        given = _given(field)
        if given is None:
            continue
        found = [i for i in found if _token(normalize(given), plain[i])]
        if not found:
            return about, f'{label} "{given}" not on the same line as "{row.test_name}"'
        about = next((i for i in found if i not in taken), about)
    wrong = _wrong_kind(row)
    if wrong:
        return about, wrong
    free = [i for i in found if i not in taken]
    if not free:
        return None, f'the line of "{row.test_name}" was already copied'
    reasons = []
    for i in free:
        reason = _mismatch(row, _columns(lines[i]))
        if reason is None:
            return i, None
        reasons.append(reason)
    return free[0], reasons[0]


def check_row(row, page_text: str) -> str | None:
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
