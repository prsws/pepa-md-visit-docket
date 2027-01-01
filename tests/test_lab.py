"""M3: lab extraction (spec sections 5, 7 and 10). The model is the fake one
from conftest.py; every value it returns is checked against the page."""
import datetime

from conftest import (
    LAB_PAGE_ROWS,
    NO_ROWS,
    FakeModel,
    lab_page,
    local_resolver,
    scanned_page,
    text_page,
)
from md_visit_docket import cli
from md_visit_docket.docket import STATUS_MODEL_OUTPUT_INVALID, STATUS_TRANSCRIBED
from md_visit_docket.endpoint import ModelClient
from md_visit_docket.extractors.lab import LabExtractor
from md_visit_docket.pdftext import read_pdf
from md_visit_docket.prompts import compact
from md_visit_docket.schemas import LabRow
from md_visit_docket.verify import check_row

EN_DASH = chr(0x2013)
PAGE = (
    "   LABORATORIO CLINICO DE PRUEBA\n"
    "   Glucosa            104     mg/dL    70" + EN_DASH + "99     H\n"
    "   Creatinina         0.9     mg/dL    0.7-1.3\n"
    "   Hemoglobina A1c    5,8     %        < 5.7      Alto\n"
    "   Bilirrubina        <0.5    mg/dL    0.1-1.2\n"
)


def row(test_name, value, unit=None, reference_range=None, flag=None):
    return LabRow(test_name=test_name, value=value, unit=unit,
                  reference_range=reference_range, flag=flag)


def _client(fake):
    return ModelClient("http://192.168.10.5:7999/v1", "test-model", fake.client())


# --- the same-line check ---------------------------------------------------

def test_a_row_as_printed_passes():
    assert check_row(row("Glucosa", "104", "mg/dL", "70-99", "H"), PAGE) is None
    assert check_row(row("Creatinina", "0.9", "mg/dL", "0.7-1.3"), PAGE) is None
    assert check_row(row("Bilirrubina", "<0.5", "mg/dL", "0.1-1.2"), PAGE) is None


def test_spanish_and_spaced_text_passes_unchanged():
    assert check_row(row("Hemoglobina A1c", "5,8", "%", "< 5.7", "Alto"),
                     PAGE) is None


def test_range_with_en_dash_matches_a_hyphen():
    assert check_row(row("Glucosa", "104", "mg/dL", "70-99", "H"), PAGE) is None
    assert check_row(row("Glucosa", "104", "mg/dL", "70" + EN_DASH + "99", "H"), PAGE) is None


def test_invented_value_is_rejected():
    assert check_row(row("Glucosa", "140"), PAGE) == (
        'value "140" not on the same line as "Glucosa"')


def test_part_of_a_number_is_not_the_number():
    assert check_row(row("Glucosa", "10"), PAGE) is not None
    assert check_row(row("Glucosa", "04"), PAGE) is not None


def test_value_from_another_line_is_rejected():
    assert check_row(row("Creatinina", "104"), PAGE) == (
        'value "104" not on the same line as "Creatinina"')


def test_decimal_separator_is_not_normalized():
    assert check_row(row("Hemoglobina A1c", "5.8"), PAGE) == (
        'value "5.8" not on the same line as "Hemoglobina A1c"')


def test_flag_not_printed_on_the_row_is_rejected():
    assert check_row(row("Creatinina", "0.9", flag="H"), PAGE) == (
        'flag "H" not on the same line as "Creatinina"')


def test_wrong_unit_or_range_is_rejected():
    assert check_row(row("Glucosa", "104", unit="mg/dl"), PAGE) == (
        'unit "mg/dl" not on the same line as "Glucosa"')
    assert check_row(row("Glucosa", "104", reference_range="70-100"), PAGE) == (
        'reference range "70-100" not on the same line as "Glucosa"')


def test_unknown_test_name_is_rejected():
    assert check_row(row("Colesterol", "180"), PAGE) == (
        'test name "Colesterol" not found on the page')


def test_blank_fields_count_as_not_given():
    assert check_row(row("Creatinina", "0.9", "mg/dL", "0.7-1.3", flag=" "), PAGE) is None
    assert check_row(row("Glucosa", "104", unit="  ", flag=""), PAGE) == (
        'also printed on the line of "Glucosa" and not copied: "mg/dL 70-99 H"')
    assert check_row(row("Glucosa", "  "), PAGE) == 'no value for "Glucosa"'


# --- the extractor ---------------------------------------------------------

def test_lab_rows_are_kept_with_their_page(make_pdf):
    fake = FakeModel(lab_replies=[LAB_PAGE_ROWS, NO_ROWS])
    doc = read_pdf(make_pdf("labs.pdf", lab_page(),
                            text_page(["Comentarios del laboratorio aqui"])))
    result = LabExtractor().extract(doc, _client(fake))
    assert result.status == STATUS_TRANSCRIBED
    assert [(r.page, r.test_name, r.value, r.unit, r.reference_range, r.flag)
            for r in result.rows] == [
        (1, "Glucosa", "104", "mg/dL", "70-99", "H"),
        (1, "Creatinina", "0.9", "mg/dL", "0.7-1.3", None),
        (1, "Hemoglobina A1c", "5.8", "%", "< 5.7", "Alto"),
    ]
    assert result.rejected == []
    assert len(fake.lab_bodies) == 2


def test_each_call_carries_only_its_own_page(make_pdf):
    fake = FakeModel(lab_replies=[NO_ROWS, NO_ROWS])
    doc = read_pdf(make_pdf("labs.pdf", text_page(["FIRST PAGE ONLY words"]),
                            text_page(["SECOND PAGE ONLY words"])))
    LabExtractor().extract(doc, _client(fake))
    # layout text may space words unevenly, so compare with spaces collapsed
    first, second = [" ".join(b["messages"][1]["content"].split())
                     for b in fake.lab_bodies]
    assert first.startswith("Text of page 1:")
    assert "FIRST PAGE ONLY" in first and "SECOND PAGE ONLY" not in first
    assert second.startswith("Text of page 2:")
    assert "SECOND PAGE ONLY" in second and "FIRST PAGE ONLY" not in second


def test_a_page_with_no_text_is_not_sent(make_pdf):
    fake = FakeModel(lab_replies=[LAB_PAGE_ROWS])
    doc = read_pdf(make_pdf("labs.pdf", lab_page(), scanned_page()))
    result = LabExtractor().extract(doc, _client(fake))
    assert len(fake.lab_bodies) == 1
    assert len(result.rows) == 3


def test_invented_row_goes_to_rejected(make_pdf):
    reply = {"rows": LAB_PAGE_ROWS["rows"] + [
        {"test_name": "Colesterol", "value": "180", "unit": "mg/dL",
         "reference_range": None, "flag": None},
        {"test_name": "Glucosa", "value": "140", "unit": None,
         "reference_range": None, "flag": None},
    ]}
    fake = FakeModel(lab_replies=[reply])
    result = LabExtractor().extract(read_pdf(make_pdf("labs.pdf")), _client(fake))
    assert len(result.rows) == 3
    assert [(r.file, r.page, r.what, r.reason) for r in result.rejected] == [
        ("labs.pdf", "1", 'Row "Colesterol"',
         'test name "Colesterol" not found on the page'),
        ("labs.pdf", "1", 'Row "Glucosa"',
         'value "140" not on the same line as "Glucosa"'),
    ]


def test_invented_flag_rejects_the_whole_row(make_pdf):
    rows = [dict(r) for r in LAB_PAGE_ROWS["rows"]]
    rows[1]["flag"] = "H"  # Creatinina has no flag printed
    fake = FakeModel(lab_replies=[{"rows": rows}])
    result = LabExtractor().extract(read_pdf(make_pdf("labs.pdf")), _client(fake))
    assert [r.test_name for r in result.rows] == ["Glucosa", "Hemoglobina A1c"]
    assert result.rejected[0].reason == 'flag "H" not on the same line as "Creatinina"'


def test_bad_output_on_one_page_is_listed_and_the_rest_kept(make_pdf):
    fake = FakeModel(lab_replies=["nonsense", "still nonsense", LAB_PAGE_ROWS])
    doc = read_pdf(make_pdf("labs.pdf", lab_page(title="PAGINA UNO"),
                            lab_page(title="PAGINA DOS")))
    result = LabExtractor().extract(doc, _client(fake))
    assert result.status == STATUS_TRANSCRIBED
    assert [(r.page, r.what, r.reason) for r in result.rejected] == [
        ("1", "Page", "model output invalid")]
    assert {r.page for r in result.rows} == {2}


def test_bad_output_on_every_page_marks_the_document(make_pdf):
    fake = FakeModel(lab_replies=["x", "y"])
    result = LabExtractor().extract(read_pdf(make_pdf("labs.pdf")), _client(fake))
    assert result.status == STATUS_MODEL_OUTPUT_INVALID
    assert result.rows == []


# --- the docket ------------------------------------------------------------

def _docket(tmp_path, fake, *paths):
    out = tmp_path / "docket.md"
    code = cli.main([str(p) for p in paths] + ["-o", str(out)],
                    now=datetime.datetime(2026, 11, 5, 15, 30),
                    http=fake.client(), resolve=local_resolver,
                    environ={"PEPA_DOCKET_MODEL": "test-model"})
    assert code == (4 if any("scan" in p.name for p in paths) else 0)
    return out.read_text()


def test_results_table_in_the_docket(make_pdf, tmp_path):
    text = _docket(tmp_path, FakeModel(), make_pdf("01-labs.pdf"))
    section = text[text.index("## Results"):text.index("## Rejected")]
    assert section.startswith("## Results " + chr(0x2014) + " 01-labs.pdf\n")
    assert ("| Test (as printed) | Value | Unit | Reference range "
            "| Lab flag | Page |") in section
    assert "| Glucosa | 104 | mg/dL | 70-99 | H | 1 |" in section
    assert "| Creatinina | 0.9 | mg/dL | 0.7-1.3 | (none printed) | 1 |" in section
    assert "| Hemoglobina A1c | 5.8 | % | < 5.7 | Alto | 1 |" in section


def test_rejected_rows_reach_the_docket(make_pdf, tmp_path):
    reply = {"rows": [{"test_name": "Glucosa", "value": "140", "unit": None,
                       "reference_range": None, "flag": None}]}
    text = _docket(tmp_path, FakeModel(lab_replies=[reply]),
                   make_pdf("01-labs.pdf"))
    assert "No test results could be read." in text and "No test results found." not in text
    assert "**Not complete: 3 items not read, see page 1.**" in text
    assert "| Transcribed; 3 items not read, see page 1 |" in text
    assert ('| 01-labs.pdf | 1 | Row "Glucosa" '
            '| value "140" not on the same line as "Glucosa" |') in text
    assert "| 140 |" not in text.split("## Rejected")[0]


def test_only_transcribed_documents_get_results(make_pdf, tmp_path):
    other = {"doc_type": "other", "patient_name": None, "service_date": None,
             "source_name": None}
    fake = FakeModel(replies=[other])
    text = _docket(tmp_path, fake, make_pdf("01-xray.pdf"),
                   make_pdf("02-scan.pdf", scanned_page()))
    assert "## Results" not in text
    assert fake.lab_bodies == []


def test_page_text_sent_is_compacted_but_not_changed():
    page = "\n\n   Glucosa      104   mg/dL      \n\n\n\n\n   Creatinina   0.9   \n\n"
    assert compact(page) == "   Glucosa      104   mg/dL\n\n   Creatinina   0.9"


# --- dot leaders (a real lab joins name, unit and value with dots) ----------

LEADER_PAGE = (
    "   WHITE BLOOD COUNT...........X10-3/C.MM.. 7.20 [* ]      4.80   10.80\n"
    "   NEUTROPHILS.................%........... 58.20 [ *]    37.00   80.00\n"
    "   NEUTROPHILS ................x 10^3...... 3.70 [ * ]     2.00    6.90\n"
    "   COLOR...................................AMBER         YELLOW\n"
    "   BILIRUBIN ..................MG/DL.......TRACE         NEGATIVE\n"
    "   HIGH DENSITY LIPOPROTEIN CHOMG/DL....... 61.00 [* ]    40.00   85.00\n"
    "   ESTIMATED AVERAGE GLUCOSE..eAg...mg/dL.. 101.50 [ *]   70.00  126.00\n"
)


def test_dot_leaders_are_spacing():
    assert check_row(row("WHITE BLOOD COUNT", "7.20", "X10-3/C.MM",
                         "4.80   10.80"), LEADER_PAGE) is None
    assert check_row(row("NEUTROPHILS", "58.20", "%", "37.00   80.00"),
                     LEADER_PAGE) is None
    assert check_row(row("NEUTROPHILS", "3.70", "x 10^3", "2.00 6.90"), LEADER_PAGE) is None
    assert check_row(row("COLOR", "AMBER", None, "YELLOW"), LEADER_PAGE) is None
    assert check_row(row("BILIRUBIN", "TRACE", "MG/DL", "NEGATIVE"), LEADER_PAGE) is None


def test_the_row_must_still_be_on_its_own_line():
    assert check_row(row("NEUTROPHILS", "58.20", "x 10^3"), LEADER_PAGE) == (
        'unit "x 10^3" not on the same line as "NEUTROPHILS"')
    assert check_row(row("NEUTROPHILS", "7.20"), LEADER_PAGE) is not None


def test_a_single_dot_is_never_spacing():
    assert check_row(row("WHITE BLOOD COUNT", "7 20"), LEADER_PAGE) is not None
    assert check_row(row("WHITE BLOOD COUNT", "720"), LEADER_PAGE) is not None


def test_a_name_run_into_its_unit_is_still_rejected():
    # the lab printed CHO and MG/DL with no space or dot between them
    reason = check_row(row("HIGH DENSITY LIPOPROTEIN CHO", "61.00"), LEADER_PAGE)
    assert reason == ('test name "HIGH DENSITY LIPOPROTEIN CHO" not found on '
                      'the page')


def test_bar_graphic_given_as_a_flag_is_rejected():
    assert check_row(row("NEUTROPHILS", "58.20", flag="[*]"), LEADER_PAGE) == (
        'flag "[*]" not on the same line as "NEUTROPHILS"')


def test_prompts_name_the_known_traps():
    from md_visit_docket.prompts import CLASSIFY_PROMPT, LAB_PAGE_PROMPT
    assert "doctor or physician who ordered" in CLASSIFY_PROMPT
    assert "[ * ] is not a flag" in LAB_PAGE_PROMPT
    assert "without those dots" in LAB_PAGE_PROMPT
