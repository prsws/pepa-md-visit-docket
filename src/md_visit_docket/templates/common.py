"""What the templates share: what they return (a Report of lab results or a
Reading of an imaging study), the ways they can refuse, and the helpers for
reading dotted lines."""
import re
import unicodedata
from dataclasses import dataclass, field

from md_visit_docket.codes import Coded


class NotReadable(Exception):
    """The report as a whole cannot be read. It is raised with a reason from
    codes.py, which never quotes the page."""

    @property
    def reason(self) -> Coded:
        return self.args[0]


class NotThisLab(NotReadable):
    """Not from this template's lab or clinic: another template may try. Its
    text never reaches the docket, so it needs no code."""


class Unsafe(Exception):
    """One line cannot be read safely. It is raised with a reason from codes.py,
    which never quotes the line."""

    @property
    def reason(self) -> Coded:
        return self.args[0]


@dataclass
class Report:
    template: str      # the id of the template that read it
    lab: str           # the lab's name, as printed
    date: str          # YYYY-MM-DD
    date_printed: str  # the same date, as printed
    date_label: str    # the words the report prints beside the date
    rows: list = field(default_factory=list)     # test_name, value, unit, low, high, page, printed_line
    flagged: list = field(default_factory=list)  # page, reason, printed_line
    other: list = field(default_factory=list)    # (page, text) of lines that are not tests
    patient: str = ""                            # as printed; empty when it was not found
    notes: list = field(default_factory=list)    # page, where, text: what else the lab printed


@dataclass
class Section:
    role: str        # one of ROLES
    heading: str     # as printed, without the colon
    paragraphs: list


@dataclass
class Reading:
    """An imaging study as read by a radiologist. Text is copied word for word."""
    template: str
    source: str        # the clinic's name
    patient: str       # this and the next five as printed
    date_printed: str
    exam: str
    physician: str
    signed_by: str     # empty when there is no signature line
    sections: list = field(default_factory=list)  # Section
    left_out: list = field(default_factory=list)  # headings known and not copied
    flagged: list = field(default_factory=list)   # page, what, reason


# What a Reading can hold, in the order the docket shows it.
ROLES = ("Reason for exam", "Comparison", "Impression", "Findings")


def plain(text):
    """Capitals without accents, for recognizing fixed words. Never used for what is copied."""
    text = unicodedata.normalize("NFKD", text)
    return squash("".join(c for c in text if not unicodedata.combining(c))).upper()


def same_person(a, b):
    """Whether two printed names can be the same person's: every word of the shorter
    name is in the other, an initial standing for a word, with two whole words alike.
    Order, accents, capitals, punctuation and a final (M) or (F) do not count."""
    a, b = (re.findall(r"\w+", re.sub(r"\((?:M|F)\)\s*$", "", plain(name))) for name in (a, b))
    alike = 0
    for word in list(a):
        if word in b:
            a.remove(word)
            b.remove(word)
            alike += len(word) > 1
    short, long = sorted((a, b), key=len)
    for word in short:
        match = next((w for w in long if w[0] == word[0] and 1 in (len(w), len(word))), None)
        if match is None:
            return False
        long.remove(match)
    return alike >= 2


# ---------------------------------------------------------------- dotted lines

# Leader dots: two or more, or one before a space. A dot that starts a number (" .45") is not one.
# One dot is only a candidate, because names have them too ("VIT. D"): see leaders().
DOT = r"(?:(?<!\s)\.|\.(?!\d))"
LEADER = re.compile(rf"\s*(?P<many>{DOT}(?:\s*{DOT})+)\s*|{DOT}\s+")
NUMBER = r"[<>]?=?\d+(?:[.,]\d+)*|[<>]=?[.,]\d+|[.,]\d+"
UNITS = sorted(
    "MG/DL G/DL NG/DL UG/DL MCG/DL MG/L G/L NG/ML PG/ML UG/ML MCG/ML UIU/ML MIU/ML MIU/L IU/ML "
    "IU/L U/L U/ML MMOL/L UMOL/L NMOL/L PMOL/L MEQ/L MM/HR /HPF /LPF X10-3/C.MM X10-6/C.MM".split(),
    key=len, reverse=True)
# Results printed as words. Needed only where nothing else shows where a result ends.
WORDS = sorted(
    ["SLIGHTLY CLOUDY", "NONE SEEN", "NOT DETECTED", "NON REACTIVE", "NON-REACTIVE"]
    + "NEGATIVE POSITIVE TRACE FEW RARE OCCASIONAL MODERATE MANY NONE CLEAR HAZY CLOUDY TURBID YELLOW "
      "STRAW AMBER NORMAL ABNORMAL DETECTED REACTIVE NEGATIVO POSITIVO TRAZAS NORMALES".split(),
    key=len, reverse=True)
WORD = rf"(?:{'|'.join(map(re.escape, WORDS))})(?=\s|$)"
AMOUNT = rf"(?:\d+-\d+|\d\+|{NUMBER})(?=\s|$)"
ONE_DOT_THEN = re.compile(  # what must follow a single dot for it to be a worn-down leader
    rf"(?:{'|'.join(map(re.escape, UNITS))}|%|x10\^\d)(?=[\s.]|$)|{WORD}"
    rf"|{AMOUNT}(?=\s*(?:$|[\[\]*]|{AMOUNT}|{WORD})|\s\s)", re.I)


def leaders(text):
    """The runs of leader dots in a line. One dot counts only before a unit or a result, or after a unit."""
    found = []
    for m in LEADER.finditer(text):
        after_unit = found and is_unit(text[found[-1].end():m.start()].strip())
        if m["many"] or after_unit or ONE_DOT_THEN.match(text, m.end()):
            found.append(m)
    return found


def squash(s):
    return " ".join(s.split())


def is_unit(s):
    return bool(re.fullmatch(r"\S*[/%^]\S*", s))


def text_lines(path):
    """The PDF's own characters laid on lines, with gaps kept as runs of spaces."""
    import pdfplumber
    out = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            for ln in page.extract_text_lines(return_chars=True):
                chars = [c for c in ln["chars"] if c["text"].strip()]
                if not chars:
                    continue
                width = sorted(c["width"] for c in chars)[len(chars) // 2] or 1
                text, right = "", None
                for c in chars:
                    if right is not None:
                        gap = (c["x0"] - right) / width
                        text += " " * max(round(gap), gap > 0.2)  # a narrow space is still a space
                    text, right = text + c["text"], c["x1"]
                out.append((number, text))
    return out
