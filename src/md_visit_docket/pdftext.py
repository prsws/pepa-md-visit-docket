"""Open each PDF, check it, fingerprint it and read its text (spec section 5)."""
import contextlib
import ctypes
import hashlib
import io
import logging
from dataclasses import dataclass, field, replace
from pathlib import Path

import pdfplumber
import pypdfium2
import pypdfium2.raw as pdfium
from pypdf import PdfReader

from md_visit_docket.codes import Coded, reason
from md_visit_docket.collect import InputError, Unreadable

# Its remarks on a damaged file can quote the file. The docket says what matters.
logging.getLogger("pypdf").setLevel(logging.CRITICAL)

# Fewer non-whitespace characters than this in the whole document means the
# PDF has no text layer (a scan). Spec section 5, step 4.
TEXT_LAYER_MIN_CHARS = 40

# Pictures covering at least this share of a page make it a picture of a page.
PAGE_PICTURE_SHARE = 0.8
# What a person can add on top of a page and write words in. A link is not one:
# its words describe it.
_NOTES = {pdfium.FPDF_ANNOT_TEXT, pdfium.FPDF_ANNOT_FREETEXT, pdfium.FPDF_ANNOT_STAMP, pdfium.FPDF_ANNOT_INK,
          pdfium.FPDF_ANNOT_HIGHLIGHT, pdfium.FPDF_ANNOT_UNDERLINE, pdfium.FPDF_ANNOT_SQUIGGLY,
          pdfium.FPDF_ANNOT_STRIKEOUT, pdfium.FPDF_ANNOT_CARET, pdfium.FPDF_ANNOT_LINE, pdfium.FPDF_ANNOT_SQUARE,
          pdfium.FPDF_ANNOT_CIRCLE, pdfium.FPDF_ANNOT_POLYGON, pdfium.FPDF_ANNOT_POLYLINE}
_INVISIBLE = (pdfium.FPDF_TEXTRENDERMODE_INVISIBLE, pdfium.FPDF_TEXTRENDERMODE_CLIP)


@dataclass
class PdfDoc:
    path: Path
    name: str
    sha256: str
    page_count: int
    pages: list[str]  # text of each page, layout kept; index 0 is page 1
    hidden_text: bool = False  # a page is a picture with text behind it
    forms: dict[int, int] = field(default_factory=dict)  # page, from 1: its filled form boxes, which are in no text
    notes: dict[int, int] = field(default_factory=dict)  # page, from 1: its notes, which are in no text either
    problem: Coded = Coded()  # why the file could not be read; then there are no pages

    @property
    def has_text_layer(self) -> bool:
        chars = sum(len("".join(text.split())) for text in self.pages)
        return chars >= TEXT_LAYER_MIN_CHARS

    @property
    def is_scan(self) -> bool:
        return not self.problem and (self.hidden_text or not self.has_text_layer)


def place(item) -> tuple:
    """Left, bottom, right, top on the page, also for an item inside a group
    that has its own scale or position."""
    place, group = item.get_bounds(), item.container
    while group is not None:
        place, group = group.get_matrix().on_rect(*place), group.container
    return place


def _is_solid(picture) -> bool:
    """False for a see-through picture, such as a watermark. Judged by most of
    the picture, because a tilted scan has empty corners."""
    if pdfium.FPDFPageObj_HasTransparency(picture):
        return False
    image = picture.get_bitmap(render=True).to_pil()
    if "A" not in image.getbands():
        return True
    opaque = image.getchannel("A").histogram()[255]
    return opaque > image.width * image.height / 2


def _has_text_behind_picture(page) -> bool:
    """True when pictures cover the page and some of its text cannot be seen:
    it is invisible, or a solid picture was drawn over it. Scanners add such
    text, and it is their guess. Text on top of a picture, or under a
    see-through watermark, is not hidden."""
    left, bottom, right, top = page.get_cropbox()
    pictures, texts = [], []
    for order, item in enumerate(page.get_objects(max_depth=5)):
        if item.type == pdfium.FPDF_PAGEOBJ_IMAGE:
            pictures.append((order, place(item), item))
        elif item.type == pdfium.FPDF_PAGEOBJ_TEXT:
            mode = pdfium.FPDFTextObj_GetTextRenderMode(item)
            texts.append((order, place(item), mode))
    covered = sum(max(0, min(r, right) - max(l, left)) * max(0, min(t, top) - max(b, bottom))
                  for _, (l, b, r, t), _ in pictures)
    if covered < PAGE_PICTURE_SHARE * (right - left) * (top - bottom):
        return False

    def hidden(order, bounds, mode):
        x, y = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
        return mode in _INVISIBLE or any(
            later > order and l <= x <= r and b <= y <= t and _is_solid(picture)
            for later, (l, b, r, t), picture in pictures)
    return any(hidden(*text) for text in texts)


def _words(ask, *about) -> str:
    """The text that a function of the library gives, which is asked for its length first."""
    length = ask(*about, None, 0)
    space = ctypes.create_string_buffer(length)
    ask(*about, ctypes.cast(space, ctypes.POINTER(pdfium.FPDF_WCHAR)), length)
    return space.raw.decode("utf-16-le", "replace").rstrip("\0")


def _is_filled(box, form) -> bool:
    """Something was typed, chosen or ticked in this box of a form."""
    tick = _words(pdfium.FPDFAnnot_GetStringValue, box, b"AS")  # only what can be ticked has it
    if tick:
        return tick != "Off"
    if form:
        return bool(_words(pdfium.FPDFAnnot_GetFormFieldValue, form, box).strip())
    # A box left behind by a form that is not there any more.
    return bool(_words(pdfium.FPDFAnnot_GetStringValue, box, b"V").strip())


def _added(page) -> tuple[int, int]:
    """How many filled boxes of a form, and how many notes with words, are on top
    of a page. They are not part of its text. What is never shown does not count."""
    boxes = notes = 0
    for number in range(pdfium.FPDFPage_GetAnnotCount(page)):
        item = pdfium.FPDFPage_GetAnnot(page, number)
        try:
            kind = pdfium.FPDFAnnot_GetSubtype(item)
            if pdfium.FPDFAnnot_GetFlags(item) & pdfium.FPDF_ANNOT_FLAG_HIDDEN:
                continue
            if kind == pdfium.FPDF_ANNOT_WIDGET:
                boxes += _is_filled(item, page.formenv)
            elif kind in _NOTES:
                notes += bool(_words(pdfium.FPDFAnnot_GetStringValue, item, b"Contents").strip())
        finally:
            pdfium.FPDFPage_CloseAnnot(item)
    return boxes, notes


def read_pdf(path: Path) -> PdfDoc:
    """Read one PDF. Raises InputError when it is not there, Unreadable when it
    cannot be read, each with a plain reason. Never writes."""
    if not path.exists():
        raise InputError(f"{path}: not found")
    if not path.is_file():
        raise InputError(f"{path}: not a file")
    try:
        data = path.read_bytes()
    except OSError:
        raise Unreadable(path, reason("file_not_readable")) from None
    sha256 = hashlib.sha256(data).hexdigest()
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise Unreadable(path, reason("file_locked"), sha256)
        page_count = len(reader.pages)
    except InputError:
        raise
    except Exception:
        raise Unreadable(path, reason("file_damaged"), sha256) from None
    if page_count == 0:
        raise Unreadable(path, reason("file_no_pages"), sha256)
    try:
        with pdfplumber.open(io.BytesIO(data), password="") as pdf:
            pages = [page.extract_text(layout=True) or "" for page in pdf.pages]
        with pypdfium2.PdfDocument(data) as pdf:
            pdf.init_forms()  # before any page is opened
            drawn = len(pdf)
            hidden_text, forms, notes = False, {}, {}
            for number, page in enumerate(pdf, 1):
                hidden_text = hidden_text or _has_text_behind_picture(page)
                boxes, written = _added(page)
                if boxes:
                    forms[number] = boxes
                if written:
                    notes[number] = written
    except Exception:
        raise Unreadable(path, reason("file_text_unreadable"), sha256) from None
    if not page_count == len(pages) == drawn:  # a reader skips a page it cannot find
        raise Unreadable(path, reason("file_pages_missing"), sha256)
    return PdfDoc(
        path=path,
        name=path.name,
        sha256=sha256,
        page_count=page_count,
        pages=pages,
        hidden_text=hidden_text,
        forms=forms,
        notes=notes,
    )


def count_pages(path: Path) -> int:
    """How many pages a PDF has, without reading their text. 0 when it cannot be
    opened: why is said when it is read. It does not use pypdfium2."""
    try:
        reader = PdfReader(io.BytesIO(path.read_bytes()))
        if reader.is_encrypted and not reader.decrypt(""):
            return 0
        return len(reader.pages)
    except Exception:
        return 0


def draw_page(path: Path, number: int, pixels: int):
    """A page, from 1, as a picture with this many pixels on its longer side. With
    what was typed in the fields of a form, which the library leaves out unless
    told. None when there is no such page. It uses pypdfium2."""
    with pypdfium2.PdfDocument(path) as pdf:
        pdf.init_forms()  # before any page is opened
        if not 1 <= number <= len(pdf):
            return None
        page = pdf[number - 1]
        # Half a pixel less, because the size is rounded up.
        drawn = page.render(scale=(pixels - 0.5) / max(page.get_size()))
        return drawn.to_pil().convert("RGB").copy()  # its own memory, not the library's


def read_all(paths: list[Path], names: list[str] | None = None,
             opening=lambda number: contextlib.nullcontext()) -> list[PdfDoc]:
    """Read every input. A file that cannot be read is kept with its problem, so
    that the others are not lost. Raises InputError, naming every bad file, when
    one is not there.

    names: the ones to show, in place of the paths' own.
    opening: gives what to hold while the PDF with this number, from 1, is open."""
    docs, problems, missing = [], [], False
    for number, path in enumerate(paths, 1):
        name = names[number - 1] if names else path.name
        with opening(number):
            try:
                docs.append(replace(read_pdf(path), name=name))
            except Unreadable as e:
                problems.append(str(e))
                docs.append(PdfDoc(path, name, e.sha256, 0, [], problem=e.reason))
            except InputError as e:
                problems.append(str(e))
                missing = True
    if missing:
        raise InputError("\n".join(problems))
    return docs
