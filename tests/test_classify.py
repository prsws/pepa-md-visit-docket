"""M2: one document through classification and its extractor (spec section 5).
The model is the fake one from conftest.py."""
from conftest import CLASSIFY_LAB, lab_page, scanned_page, text_page
from md_visit_docket.classify import process
from md_visit_docket.docket import (
    NOT_PRINTED,
    STATUS_MODEL_OUTPUT_INVALID,
    STATUS_NO_TEXT_LAYER,
    STATUS_TRANSCRIBED,
)
from md_visit_docket.endpoint import ModelClient
from md_visit_docket.extractors.stub import STATUS_NOT_IN_V1
from md_visit_docket.pdftext import read_pdf
from md_visit_docket.prompts import CLASSIFY_ID, LAB_PAGE_ID


def _client(fake):
    return ModelClient("http://192.168.10.5:7999/v1", "test-model", fake.client())


def _other(**fields):
    reply = {"doc_type": "other", "patient_name": None, "service_date": None,
             "source_name": None}
    reply.update(fields)
    return reply


def test_scanned_document_makes_no_call(make_pdf, fake_model):
    fake = fake_model()
    result = process(read_pdf(make_pdf("scan.pdf", scanned_page())), _client(fake))
    assert result.row.status == STATUS_NO_TEXT_LAYER
    assert result.rejected == []
    assert fake.requests == []


def test_lab_document_copies_printed_fields(make_pdf, fake_model):
    fake = fake_model()
    result = process(read_pdf(make_pdf("labs.pdf")), _client(fake))
    assert result.doc_type == "lab_result"
    assert result.row.status == STATUS_TRANSCRIBED
    assert result.row.patient == "PERSONA DE PRUEBA"
    assert result.row.source == "LABORATORIO CLINICO DE PRUEBA"
    assert result.row.service_date == NOT_PRINTED
    assert result.rejected == []
    assert len(fake.chat_bodies) == 2  # classification, then the one page


def test_classification_sends_page_one_only(make_pdf, fake_model):
    fake = fake_model()
    path = make_pdf("two.pdf", lab_page(), text_page(["SECOND PAGE MARKER words"]))
    process(read_pdf(path), _client(fake))
    body = fake.chat_bodies[0]
    message = body["messages"][1]["content"]
    assert "Glucosa" in message
    assert "SECOND PAGE MARKER" not in message
    assert "2 page(s)" in message
    assert body["messages"][0]["content"].startswith("You are copying")


def test_other_document_gets_the_stub(make_pdf, fake_model):
    fake = fake_model(replies=[_other(patient_name="PERSONA DE PRUEBA")])
    result = process(read_pdf(make_pdf("xray.pdf")), _client(fake))
    assert result.row.status == STATUS_NOT_IN_V1
    assert result.row.patient == "PERSONA DE PRUEBA"
    assert len(fake.chat_bodies) == 1


def test_unknown_document_gets_the_stub(make_pdf, fake_model):
    fake = fake_model(replies=[_other(doc_type="unknown")])
    result = process(read_pdf(make_pdf("what.pdf")), _client(fake))
    assert result.row.status == STATUS_NOT_IN_V1


def test_field_not_on_the_page_is_rejected(make_pdf, fake_model):
    reply = dict(CLASSIFY_LAB, patient_name="JOSE REYES",
                 service_date="11/05/2026")
    fake = fake_model(replies=[reply])
    result = process(read_pdf(make_pdf("labs.pdf")), _client(fake))
    assert result.row.patient == NOT_PRINTED
    assert result.row.service_date == NOT_PRINTED
    assert result.row.source == "LABORATORIO CLINICO DE PRUEBA"
    found = [(r.file, r.page, r.what, r.reason) for r in result.rejected]
    assert found == [
        ("labs.pdf", "1", 'Patient name "JOSE REYES"', "not found on page 1"),
        ("labs.pdf", "1", 'Service date "11/05/2026"', "not found on page 1"),
    ]


def test_blank_field_is_not_printed_and_not_rejected(make_pdf, fake_model):
    fake = fake_model(replies=[dict(CLASSIFY_LAB, patient_name="  ")])
    result = process(read_pdf(make_pdf("labs.pdf")), _client(fake))
    assert result.row.patient == NOT_PRINTED
    assert result.rejected == []


def test_two_bad_replies_mark_the_document(make_pdf, fake_model):
    fake = fake_model(replies=["nonsense", {"doc_type": "lab_result"}])
    result = process(read_pdf(make_pdf("labs.pdf")), _client(fake))
    assert result.row.status == STATUS_MODEL_OUTPUT_INVALID
    assert [(r.what, r.reason) for r in result.rejected] == [
        ("Classification", "model output invalid")]
    assert len(fake.chat_bodies) == 2


def test_prompt_id_is_recorded(make_pdf, fake_model):
    client = _client(fake_model())
    process(read_pdf(make_pdf("labs.pdf")), client)
    assert client.prompt_ids == [CLASSIFY_ID, LAB_PAGE_ID]
