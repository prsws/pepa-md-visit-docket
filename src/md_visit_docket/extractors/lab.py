"""LabExtractor: blood and urine lab results, one model call per page
(spec section 5, step 7). Every row is checked against its own page before
it is kept, and lines that may be tests the model left out are listed (spec
section 7)."""
from dataclasses import dataclass

from md_visit_docket.codes import reason, status, transcribed
from md_visit_docket.docket import RejectedItem
from md_visit_docket.endpoint import ModelOutputInvalid
from md_visit_docket.extractors.base import ExtractResult
from md_visit_docket.prompts import LAB_PAGE_ID, LAB_PAGE_PROMPT, lab_page_message
from md_visit_docket.schemas import LabPage
from md_visit_docket.verify import find_row, lines_left_out


@dataclass
class ResultRow:
    page: int
    test_name: str
    value: str
    unit: str | None
    reference_range: str | None
    flag: str | None


class LabExtractor:
    def extract(self, doc, client, asking=lambda page: None) -> ExtractResult:
        rows, rejected, pages_read = [], [], 0
        for number, text in enumerate(doc.pages, start=1):
            if not text.strip():  # nothing to ask about, but it must not go unnoticed
                rejected.append(RejectedItem(doc.name, str(number), "Page",
                                             reason("page_no_text")))
                continue
            asking(number)
            try:
                reply = client.ask(LAB_PAGE_ID, LAB_PAGE_PROMPT,
                                   lab_page_message(number, text), LabPage)
            except ModelOutputInvalid:
                rejected.append(RejectedItem(doc.name, str(number), "Page",
                                             reason("answer_invalid")))
                continue
            pages_read += 1
            lines, copied, seen = text.splitlines(), set(), set()
            for row in reply.rows:
                line, problem = find_row(row, lines, copied)
                seen.add(line)
                if problem is None:
                    copied.add(line)
                    rows.append(ResultRow(number, row.test_name, row.value,
                                          row.unit, row.reference_range,
                                          row.flag))
                else:
                    rejected.append(RejectedItem(
                        doc.name, str(number), f'Row "{row.test_name}"', problem))
            for i in lines_left_out(lines, seen - {None}):
                rejected.append(RejectedItem(
                    doc.name, str(number), f'Line "{" ".join(lines[i].split())}"',
                    reason("line_left_out")))
        return ExtractResult(transcribed() if pages_read else status("model_output_invalid"),
                             rows=rows, rejected=rejected)
