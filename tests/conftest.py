"""Synthetic PDFs, made at test time. No real document is ever used."""
import io

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

# One synthetic lab table, laid out in columns like a real report.
LAB_ROWS = [
    ("Glucosa", "104", "mg/dL", "70-99", "H"),
    ("Creatinina", "0.9", "mg/dL", "0.7-1.3", ""),
    ("Hemoglobina A1c", "5.8", "%", "< 5.7", "Alto"),
]
COLUMNS = (72, 230, 300, 370, 450)


def _canvas_pdf(draw_pages) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    for draw in draw_pages:
        draw(pdf)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def text_page(lines):
    """A page with these lines of text, top to bottom."""
    def draw(pdf):
        y = 720
        for line in lines:
            pdf.drawString(72, y, line)
            y -= 18
    return draw


def lab_page(title="LABORATORIO CLINICO DE PRUEBA", rows=LAB_ROWS):
    """A page with a heading and a lab table drawn column by column."""
    def draw(pdf):
        pdf.drawString(72, 720, title)
        pdf.drawString(72, 700, "Paciente: PERSONA DE PRUEBA")
        y = 660
        for row in rows:
            for x, value in zip(COLUMNS, row):
                if value:
                    pdf.drawString(x, y, value)
            y -= 18
    return draw


def scanned_page():
    """A page with shapes only and no text layer, like a scan."""
    def draw(pdf):
        pdf.rect(72, 500, 300, 200, fill=1)
    return draw


@pytest.fixture
def make_pdf(tmp_path):
    """make_pdf("name.pdf", page, page, ...) -> path. Pages from the helpers
    above. With no pages given, one lab page."""
    def make(name, *pages, folder=None):
        target = (folder or tmp_path) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_canvas_pdf(pages or (lab_page(),)))
        return target
    return make


@pytest.fixture
def make_encrypted_pdf(tmp_path):
    """make_encrypted_pdf(name, user_password, owner_password) -> path."""
    def make(name, user_password, owner_password):
        reader = PdfReader(io.BytesIO(_canvas_pdf((lab_page(),))))
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        writer.encrypt(user_password=user_password,
                       owner_password=owner_password)
        target = tmp_path / name
        with open(target, "wb") as handle:
            writer.write(handle)
        return target
    return make


@pytest.fixture
def make_empty_pdf(tmp_path):
    """A valid PDF file with zero pages."""
    def make(name):
        target = tmp_path / name
        with open(target, "wb") as handle:
            PdfWriter().write(handle)
        return target
    return make
