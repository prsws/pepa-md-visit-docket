"""The word-for-word check (spec section 7).

Both sides are normalized the same way: Unicode NFC, runs of whitespace
collapsed to one space, dash variants treated as one character, and dot
leaders (a run of two or more full stops, as in "GLUCOSE.......") treated as
spacing. Nothing else is normalized: case, decimal separators, < and >, and
spelling must match exactly. A single full stop is never touched, so "5.8"
stays "5.8".
"""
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


def check_row(row, page_text: str) -> str | None:
    """None when the lab row is on the page as required (spec section 7);
    otherwise the reason it is rejected.

    The test name and the value must appear, as whole words, on the same
    line of the page text. A unit, reference range or flag the model gives
    must appear, as whole words, on that same line too."""
    name = _given(row.test_name)
    value = _given(row.value)
    if name is None:
        return "no test name"
    if value is None:
        return f'no value for "{row.test_name}"'
    lines = [normalize(line) for line in page_text.splitlines()]
    candidates = [l for l in lines if _token(normalize(name), l)]
    if not candidates:
        return f'test name "{row.test_name}" not found on the page'
    candidates = [l for l in candidates if _token(normalize(value), l)]
    if not candidates:
        return f'value "{row.value}" not on the same line as "{row.test_name}"'
    for label, field in (("unit", row.unit),
                         ("reference range", row.reference_range),
                         ("flag", row.flag)):
        given = _given(field)
        if given is None:
            continue
        candidates = [l for l in candidates if _token(normalize(given), l)]
        if not candidates:
            return (f'{label} "{given}" not on the same line as '
                    f'"{row.test_name}"')
    return None
