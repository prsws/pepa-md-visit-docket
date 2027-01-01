"""Whose name is it? The model's patient is shown only when the page says so.
Every name and page here is invented."""
import pytest

from conftest import CLASSIFY_LAB, FakeModel, lab_page, local_resolver, text_page
from md_visit_docket import cli
from md_visit_docket.docket import NOT_READ
from md_visit_docket.pdftext import read_pdf
from md_visit_docket.verify import labeled_as_patient

NAME, OTHER = "DOE, INVENTED A.", "NOBODY, ALSO INVENTED"


@pytest.mark.parametrize("page", [
    "Paciente: DOE, INVENTED A.        Fecha: 3/05/2031",
    "INVENTED LAB\n   Patient Name ....  DOE, INVENTED A.",
    "PATIENT'S NAME  DOE,   INVENTED A.",
    "Nombre del paciente: DOE, INVENTED A. Edad: 50",
    "Sex: F   Patient: DOE, INVENTED A. (F)",
    "Name of patient | DOE, INVENTED A. | 50",
    "Patient Name              Birthdate     Sex\nDOE, INVENTED A.          1/02/1903     M",
    "   Paciente\n\n   DOE, INVENTED A.",
    " Patient Name   Z*Q7ABC     Patient ID   Collected Date\nDOE, INVENTED A.         50 yrs",  # a barcode's text
])
def test_a_labeled_name_is_the_patient(page):
    assert labeled_as_patient(NAME, page)


@pytest.mark.parametrize("page", [
    "DOE, INVENTED A.        Patient Number   Birthdate\n",       # the name comes first
    "Patient Number   Birthdate\nDOE, INVENTED A.   1/02/1903",   # a number's title
    "Patient number: 123   DOE, INVENTED A.",
    "Physician: DOE, INVENTED A.",
    "Patient's physician: DOE, INVENTED A.",
    "Medico del paciente: DOE, INVENTED A.",
    "Name: DOE, INVENTED A.",                                     # whose name?
    "Patient: NOBODY, ALSO INVENTED   DOE, INVENTED A.",
    "Patient: NOBODY, ALSO INVENTED\nDOE, INVENTED A.",
    "Patient    NOBODY, ALSO INVENTED\nDOE, INVENTED A.",
    "Patient    NOBODY, ALSO INVENTED   Patient ID\nDOE, INVENTED A.",
    "Patient Name   Z*Q7ABC   NOBODY, ALSO INVENTED\nDOE, INVENTED A.",
    "Patient Name      Physician\nNOBODY            DOE, INVENTED A.",
    "Outpatient: DOE, INVENTED A.",
    "Patient: DOE, INVENTED A. JUNIOR",                           # cut short
])
def test_any_other_name_is_not(page):
    assert not labeled_as_patient(NAME, page)


@pytest.mark.parametrize("text", ["  ", "Number", "Number Birthdate", "ID", "Z*Q7ABC"])
def test_titles_and_codes_are_not_names(text):
    page = "Patient Number Birthdate\nPatient ID\nPatient: Z*Q7ABC"
    assert not labeled_as_patient(text, page)


def run(tmp_path, fake, *paths):
    out = tmp_path / "docket.md"
    code = cli.main([*map(str, paths), "-o", str(out)], http=fake.client(), resolve=local_resolver,
                    environ={"PEPA_DOCKET_MODEL": "test-model"})
    return code, out.read_text()


def test_an_unlabeled_name_is_not_shown_as_the_patient(make_pdf, tmp_path):
    page = lab_page(title=OTHER)
    fake = FakeModel(replies=[dict(CLASSIFY_LAB, patient_name=OTHER, source_name=None)])
    code, text = run(tmp_path, fake, make_pdf("1.pdf", page))
    assert code == 0 and f"| 1 | 1.pdf | {NOT_READ} |" in text and "| Glucosa | 104 |" in text
    assert f'| 1.pdf | 1 | Patient name "{OTHER}" | not printed beside a word such as "Patient" |' in text
    assert OTHER not in text.split("## Rejected")[0]


def test_an_unlabeled_name_does_not_cause_a_warning_about_patients(make_pdf, tmp_path):
    fake = FakeModel(replies=[CLASSIFY_LAB, dict(CLASSIFY_LAB, patient_name=OTHER, source_name=None)])
    _, text = run(tmp_path, fake, make_pdf("1.pdf"), make_pdf("2.pdf", lab_page(title=OTHER)))
    assert "PERSONA DE PRUEBA |" in text and "More than one patient" not in text


def test_labels_survive_the_page_layout(make_pdf):
    """The same, through a real PDF, where spaces are worked out from positions."""
    def titles(pdf):
        for x, title, value in ((72, "Patient Name", NAME), (260, "Physician", OTHER), (430, "Sex", "F")):
            pdf.drawString(x, 700, title)
            pdf.drawString(x, 684, value)
        pdf.drawString(72, 600, "Nothing else on this invented page matters")
    text = read_pdf(make_pdf("t.pdf", titles)).pages[0]
    assert labeled_as_patient(NAME, text) and not labeled_as_patient(OTHER, text)
    text = read_pdf(make_pdf("s.pdf", text_page([f"Referring physician: {OTHER}", f"Patient: {NAME}"]))).pages[0]
    assert labeled_as_patient(NAME, text) and not labeled_as_patient(OTHER, text)
