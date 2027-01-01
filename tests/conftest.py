"""Synthetic PDFs and a fake model server, made at test time. No real
document is ever used and no test reaches the network."""
import io
import json
import socket

import httpx
import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from md_visit_docket import run
from md_visit_docket.codes import REASONS, STATUSES, TRANSCRIBED, Coded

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


def picture(pdf, x=0, y=0, width=letter[0], height=letter[1], see_through=False):
    """Draw a plain grey picture, page-sized unless told otherwise."""
    grey = Image.new("RGBA", (85, 110), (200, 200, 200, 60 if see_through else 255))
    image = grey if see_through else grey.convert("RGB")
    pdf.drawImage(ImageReader(image), x, y, width, height,
                  mask="auto" if see_through else None)


def invisible_text(pdf, lines):
    """Text that is in the file but cannot be seen, as scanners add it."""
    text = pdf.beginText(72, 720)
    text.setTextRenderMode(3)
    for line in lines:
        text.textLine(line)
    text.setTextRenderMode(0)
    pdf.drawText(text)


def scan_with_text(lines):
    """A scanned page to which the scanner added its own hidden text."""
    def draw(pdf):
        picture(pdf)
        invisible_text(pdf, lines)
    return draw


def check_codes(documents, rejected):
    """Every status and every reason has a code of the tables in codes.py."""
    for doc in documents:
        assert isinstance(doc.status, Coded), f"status with no code: {doc.status}"
        assert doc.status.code == TRANSCRIBED or doc.status.code in STATUSES, doc.status
        why = doc.status.details.get("reason")
        assert why is None or isinstance(why, Coded) and why.code in REASONS, f"reason with no code: {doc.status}"
    for item in rejected:
        assert isinstance(item.reason, Coded) and item.reason.code in REASONS, f"reason with no code: {item.reason}"


@pytest.fixture(autouse=True)
def every_docket_has_codes(monkeypatch):
    """In every test that makes a docket, whatever it is about."""
    real = run.render

    def checked(documents, footer, visit_date=None, rejected=(), *rest):
        check_codes(documents, rejected)
        return real(documents, footer, visit_date, rejected, *rest)
    monkeypatch.setattr(run, "render", checked)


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


# ---------------------------------------------------------------------------
# The fake model server. It answers like an OpenAI-compatible endpoint, but
# inside the test process (httpx.MockTransport); nothing leaves the machine.

CLASSIFY_LAB = {
    "doc_type": "lab_result",
    "patient_name": "PERSONA DE PRUEBA",
    "service_date": None,
    "source_name": "LABORATORIO CLINICO DE PRUEBA",
}


# What the fake model answers for a lab page: exactly the rows lab_page()
# draws, as printed.
LAB_PAGE_ROWS = {"rows": [
    {"test_name": "Glucosa", "value": "104", "unit": "mg/dL",
     "reference_range": "70-99", "flag": "H"},
    {"test_name": "Creatinina", "value": "0.9", "unit": "mg/dL",
     "reference_range": "0.7-1.3", "flag": None},
    {"test_name": "Hemoglobina A1c", "value": "5.8", "unit": "%",
     "reference_range": "< 5.7", "flag": "Alto"},
]}
NO_ROWS = {"rows": []}


def local_resolver(host, port):
    """A stand-in for socket.getaddrinfo that answers a private address."""
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.10.5", port))]


class FakeModel:
    """replies: what each classification request gets, in order; lab_replies:
    what each lab-page request gets, in order. A dict is sent as JSON text; a
    str is sent as it is. When a list runs out, its default is sent. The two
    kinds of request are told apart by their prompt."""

    def __init__(self, replies=(), default=CLASSIFY_LAB, lab_replies=(),
                 lab_default=LAB_PAGE_ROWS, models=("test-model",), down=False):
        self.replies = list(replies)
        self.default = default
        self.lab_replies = list(lab_replies)
        self.lab_default = lab_default
        self.models = list(models)
        self.down = down
        self.requests = []  # every request received, in order

    @property
    def chat_bodies(self):
        return [json.loads(r.content) for r in self.requests
                if r.url.path.endswith("/chat/completions")]

    @property
    def lab_bodies(self):
        return [b for b in self.chat_bodies
                if b["messages"][0]["content"].startswith(
                    "You are copying lab results")]

    def handler(self, request):
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("connection refused", request=request)
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200, json={"data": [{"id": m} for m in self.models]})
        system = json.loads(request.content)["messages"][0]["content"]
        if system.startswith("You are copying lab results"):
            queue, default = self.lab_replies, self.lab_default
        else:
            queue, default = self.replies, self.default
        reply = queue.pop(0) if queue else default
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(200, json={
            "model": "fake-model-1",
            "choices": [{"message": {"role": "assistant", "content": text}}],
        })

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self.handler))


@pytest.fixture
def fake_model():
    """fake_model(...) -> FakeModel; its .client() goes to the tool."""
    return FakeModel
