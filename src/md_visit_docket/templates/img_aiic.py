"""Template for one clinic's readings: Advanced Imaging & Interventional Center
(AIIC). Fixed rules, no model, no guessing.

read(path) returns a Reading. The impression, the findings, the reason for the
exam and the comparison are copied word for word; the exam, the date, the
patient, the physician and the signature are copied as printed.

The page also prints the date of birth, a record number and a PIN. The PIN opens
the images, so none of these three is ever copied or quoted in a message.

The clinic's name is not in the text of the page: it is drawn in the logo. The
template knows the clinic by the shapes of those 36 letters.
"""
import re
from dataclasses import dataclass

from md_visit_docket.templates.common import (
    NotReadable,
    NotThisLab,
    Reading,
    Section,
    squash,
)

ID = "img-aiic-v1"  # shown in the docket; changed rules get a new id
CLINIC = "Advanced Imaging & Interventional Center"

COPIED = {
    "CLINICAL INDICATION": "Reason for exam",
    "HISTORY": "Reason for exam",
    "COMPARISON": "Comparison",
    "IMPRESSION": "Impression",
    "FINDINGS": "Findings",
}
LEFT_OUT = {"DIAGNOSIS CODE", "TECHNIQUE", "NOTE"}

HEADER = [re.compile(p) for p in (
    r"Patient: (?P<patient>.+)", r"DOB: (?P<born>.+?)(?: Age: .+)?", r"Rec#: (?P<record>\S+)", r"Date: (?P<date>.+)",
    r"Physician: (?P<physician>.+?)(?: PIN: (?P<pin>\S+))?")]
DATE = re.compile(r"(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]* \d{1,2}, \d{4}")
SIGNED = re.compile(r"Electronically Signed By:\s*(.+)", re.I)
FOOTER = re.compile(r"Created by mdTimeline .*?Page (\d+) / (\d+)")
# The only sentences that may be dropped without a word.
ACCESS = re.compile(r"To access all the acquired images, kindly scan the QR code and enter the associated PIN\.")
THANKS = re.compile(r"Thank you very much for this kind referral\. As always, please feel free to contact me with "
                    r"any questions or concerns regarding .{1,80} or any other patient where I may be of assistance\.")

# The clinic's name as drawn in the logo: for each letter, the number of strokes
# and its left, bottom, right and top on the page.
LOGO = (
    (13, 123.8, 731.6, 131.7, 739.3), (56, 132.9, 731.6, 140.0, 739.3), (8, 140.4, 731.6, 147.7, 739.3),
    (13, 147.3, 731.6, 155.1, 739.3), (11, 156.4, 731.5, 162.8, 739.3), (81, 164.5, 731.5, 171.3, 739.4),
    (13, 172.9, 731.6, 178.3, 739.3), (56, 180.2, 731.6, 187.3, 739.3), (5, 125.0, 719.2, 125.8, 726.9),
    (14, 128.2, 719.2, 136.2, 726.9), (13, 137.5, 719.2, 145.3, 726.9), (83, 145.6, 719.1, 152.6, 727.0),
    (5, 154.7, 719.2, 155.6, 726.9), (11, 157.9, 719.2, 164.4, 726.9), (83, 166.0, 719.1, 173.0, 727.0),
    (143, 177.2, 719.1, 183.7, 727.0), (5, 125.0, 706.8, 125.8, 714.6), (11, 128.2, 706.8, 134.6, 714.6),
    (9, 135.9, 706.8, 141.9, 714.6), (13, 143.2, 706.8, 148.6, 714.6), (40, 150.4, 706.8, 156.5, 714.6),
    (8, 157.2, 706.8, 164.4, 714.6), (13, 165.7, 706.8, 171.1, 714.6), (11, 172.9, 706.8, 179.3, 714.6),
    (9, 180.6, 706.8, 186.6, 714.6), (5, 187.9, 706.8, 188.8, 714.6), (98, 190.4, 706.7, 198.5, 714.6),
    (11, 200.1, 706.8, 206.6, 714.6), (13, 207.8, 706.8, 215.7, 714.6), (7, 216.9, 706.8, 221.2, 714.6),
    (81, 124.2, 694.4, 131.1, 702.2), (13, 132.7, 694.4, 138.1, 702.2), (11, 139.9, 694.4, 146.4, 702.2),
    (9, 147.7, 694.4, 153.6, 702.2), (13, 154.9, 694.4, 160.3, 702.2), (40, 162.1, 694.4, 168.2, 702.2),
)
NEAR = 0.5  # points


def has_logo(path):
    """Every letter of the drawn name is on page 1, in its place."""
    import pypdfium2
    import pypdfium2.raw as pdfium

    from md_visit_docket.pdftext import place
    with pypdfium2.PdfDocument(path) as pdf:
        shapes = [(pdfium.FPDFPath_CountSegments(o), place(o)) for o in pdf[0].get_objects(max_depth=5)
                  if o.type == pdfium.FPDF_PAGEOBJ_PATH]
    return all(any(n == strokes and all(abs(a - b) <= NEAR for a, b in zip(where, letter))
                   for n, where in shapes)
               for strokes, *letter in LOGO)


# ---------------------------------------------------------------- lines and paragraphs

@dataclass
class Line:
    top: float
    size: float
    text: str
    bold: str  # the bold text it begins with


def page_lines(page):
    out = []
    for ln in page.extract_text_lines(return_chars=True):
        text, bold, still_bold, right = "", "", True, None
        for c in ln["chars"]:
            if right is not None and c["x0"] - right > 0.1 * c["size"]:
                text += " "  # a gap with no space character in it
            text, right = text + c["text"], c["x1"]
            if c["text"].strip():
                still_bold = still_bold and "bold" in c["fontname"].lower()
            if still_bold:
                bold = text
        if text.strip():
            out.append(Line(ln["top"], ln["chars"][0]["size"], squash(text), squash(bold)))
    return out


def heading(line):
    """The section heading the line begins with, without its colon, or None."""
    whole = line.bold == line.text
    if line.bold and line.bold == line.bold.upper() and re.search(r"[A-Z]{3}", line.bold) \
            and (line.bold.endswith(":") or whole):
        return line.bold.rstrip(": ")
    return None


def join(text, more):
    """Put a wrapped line back. After a hyphen inside a word, nothing is added."""
    return text + more if re.search(r"\w-$", text) else f"{text} {more}".strip()


# ---------------------------------------------------------------- the reading

def read(path):
    import pdfplumber
    if not has_logo(path):
        raise NotThisLab(f"the logo was not found: not a {CLINIC} reading")
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages) != 1:
            raise NotReadable("more than one page: this template has only been checked on one")
        lines = page_lines(pdf.pages[0])

    found = {}
    for pattern, line in zip(HEADER, lines):
        m = pattern.fullmatch(line.text)
        if not m:
            raise NotReadable("the lines at the top are different")
        found.update(m.groupdict())
    if len(lines) <= len(HEADER) or not DATE.fullmatch(found["date"]):
        raise NotReadable("the lines at the top are different")
    end = next((i for i, l in enumerate(lines) if FOOTER.fullmatch(l.text)), None)
    if end is None or FOOTER.fullmatch(lines[end].text).groups() != ("1", "1"):
        raise NotReadable("the last line of the page was not found")

    exam, sections, signed, after, last = "", [], "", False, None
    for line in lines[len(HEADER):end]:
        name, m = heading(line), SIGNED.fullmatch(line.text)
        if signed:
            after = True
        elif m:
            signed = m[1]
        elif name:
            rest = line.text[len(line.bold):].strip()
            sections.append((name, [rest] if rest else []))
        elif not sections:
            exam = join(exam, line.text)
        else:
            paragraphs = sections[-1][1]
            if paragraphs and line.top - last <= 1.6 * line.size:
                paragraphs[-1] = join(paragraphs[-1], line.text)
            else:
                paragraphs.append(line.text)
        last = line.top

    names = [name for name, _ in sections]
    if "IMPRESSION" not in names:
        raise NotReadable("no IMPRESSION heading")
    if any(names.count(n) > 1 for n in names):
        raise NotReadable("a heading is printed twice: it may hold more than one exam")
    if not exam:
        raise NotReadable("no exam name above the first heading")

    reading = Reading(ID, CLINIC, found["patient"], found["date"], exam, found["physician"], signed)

    def flag(what, reason):
        reading.flagged.append(dict(page="1", what=what, reason=reason))

    for name, paragraphs in sections:
        paragraphs = [p for p in paragraphs if not THANKS.fullmatch(p)]
        if name in COPIED:
            if paragraphs:
                reading.sections.append(Section(COPIED[name], name, paragraphs))
            elif name == "IMPRESSION":
                raise NotReadable("nothing under the IMPRESSION heading")
            else:
                flag(f"Section {name}", "nothing under the heading")
        elif name in LEFT_OUT:
            reading.left_out.append(name)
            if name == "NOTE" and any(not ACCESS.fullmatch(p) for p in paragraphs):
                flag("Section NOTE", "it says more than the usual note")
        else:
            flag(f"Section {name}", "heading not known to this template")
    if not signed:
        flag("Signature", "no signature line: the reading may not be final")
    if after:
        flag("Text after the signature", "not expected there: it may be an addition")
    if any(l.size > 2 for l in lines[end + 1:]):  # the program's own mark is 1 point high
        flag("Text below the last line", "not expected there")

    # Everything that can be shown, names of unknown headings included.
    shown = [reading.patient, exam, reading.physician, signed, *reading.left_out,
             *(f["what"] for f in reading.flagged), *(p for s in reading.sections for p in s.paragraphs)]
    if any(secret and secret in text for secret in (found["pin"], found["record"], found["born"]) for text in shown) \
            or any(re.search(r"\bPIN\b", text) for text in shown):
        raise NotReadable("the PIN, the record number or the date of birth is printed where it was not expected")
    return reading
