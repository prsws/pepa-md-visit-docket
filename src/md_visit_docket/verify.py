"""The word-for-word check (spec section 7).

Both sides are normalized the same way: Unicode NFC, runs of whitespace
collapsed to one space, and dash variants treated as one character. Nothing
else is normalized: case, decimal separators, < and >, and spelling must
match exactly.
"""
import re
import unicodedata

# hyphen-minus, hyphen, non-breaking hyphen, figure dash, en dash, em dash,
# minus sign
_DASHES = re.compile("[-\u2010\u2011\u2012\u2013\u2014\u2212]")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _DASHES.sub("-", text)
    return _SPACES.sub(" ", text).strip()


def on_page(value: str | None, page_text: str) -> bool:
    """True when the value, normalized, appears in the page text, normalized.
    An empty value is never found."""
    if value is None:
        return False
    wanted = normalize(value)
    return bool(wanted) and wanted in normalize(page_text)
