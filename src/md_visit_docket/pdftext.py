"""Open each PDF, check it, fingerprint it and read its text (spec section 5)."""
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
import pypdfium2
import pypdfium2.raw as pdfium
from pypdf import PdfReader

from md_visit_docket.collect import InputError

# Fewer non-whitespace characters than this in the whole document means the
# PDF has no text layer (a scan). Spec section 5, step 4.
TEXT_LAYER_MIN_CHARS = 40

# Pictures covering at least this share of a page make it a picture of a page.
PAGE_PICTURE_SHARE = 0.8
_INVISIBLE = (pdfium.FPDF_TEXTRENDERMODE_INVISIBLE, pdfium.FPDF_TEXTRENDERMODE_CLIP)


@dataclass
class PdfDoc:
    path: Path
    name: str
    sha256: str
    page_count: int
    pages: list[str]  # text of each page, layout kept; index 0 is page 1
    hidden_text: bool = False  # a page is a picture with text behind it

    @property
    def has_text_layer(self) -> bool:
        chars = sum(len("".join(text.split())) for text in self.pages)
        return chars >= TEXT_LAYER_MIN_CHARS

    @property
    def is_scan(self) -> bool:
        return self.hidden_text or not self.has_text_layer


def _place(item) -> tuple:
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
            pictures.append((order, _place(item), item))
        elif item.type == pdfium.FPDF_PAGEOBJ_TEXT:
            mode = pdfium.FPDFTextObj_GetTextRenderMode(item)
            texts.append((order, _place(item), mode))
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


def read_pdf(path: Path) -> PdfDoc:
    """Read one PDF. Raises InputError with a plain reason. Never writes."""
    if not path.exists():
        raise InputError(f"{path}: not found")
    if not path.is_file():
        raise InputError(f"{path}: not a file")
    try:
        data = path.read_bytes()
    except OSError:
        raise InputError(f"{path}: not readable") from None
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise InputError(f"{path}: password-protected")
        page_count = len(reader.pages)
    except InputError:
        raise
    except Exception:
        raise InputError(f"{path}: not a PDF") from None
    if page_count == 0:
        raise InputError(f"{path}: has no pages")
    try:
        with pdfplumber.open(io.BytesIO(data), password="") as pdf:
            pages = [page.extract_text(layout=True) or "" for page in pdf.pages]
        with pypdfium2.PdfDocument(data) as pdf:
            hidden_text = any(_has_text_behind_picture(page) for page in pdf)
    except Exception:
        raise InputError(f"{path}: text could not be read") from None
    return PdfDoc(
        path=path,
        name=path.name,
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=page_count,
        pages=pages,
        hidden_text=hidden_text,
    )


def read_all(paths: list[Path]) -> list[PdfDoc]:
    """Read every input; report every bad file at once, not just the first."""
    docs, problems = [], []
    for path in paths:
        try:
            docs.append(read_pdf(path))
        except InputError as e:
            problems.append(str(e))
    if problems:
        raise InputError("\n".join(problems))
    return docs
