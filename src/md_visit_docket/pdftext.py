"""Open each PDF, check it, fingerprint it and read its text (spec section 5)."""
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

from md_visit_docket.collect import InputError

# Fewer non-whitespace characters than this in the whole document means the
# PDF has no text layer (a scan). Spec section 5, step 4.
TEXT_LAYER_MIN_CHARS = 40


@dataclass
class PdfDoc:
    path: Path
    name: str
    sha256: str
    page_count: int
    pages: list[str]  # text of each page, layout kept; index 0 is page 1

    @property
    def has_text_layer(self) -> bool:
        chars = sum(len("".join(text.split())) for text in self.pages)
        return chars >= TEXT_LAYER_MIN_CHARS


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
    except Exception:
        raise InputError(f"{path}: text could not be read") from None
    return PdfDoc(
        path=path,
        name=path.name,
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=page_count,
        pages=pages,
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
