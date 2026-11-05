"""Prompt texts, each with an id recorded in the docket footer (spec section 9).

A prompt's text never changes under the same id. A new wording gets a new id.
"""

import re

_BLANK_RUNS = re.compile(r"\n{3,}")


def compact(page_text: str) -> str:
    """The page text as sent to the model: trailing spaces cut from each line
    and long runs of blank lines shortened. Words, spacing between columns and
    line order are untouched. The word-for-word check always uses the page
    text itself, not this."""
    lines = [line.rstrip() for line in page_text.splitlines()]
    return _BLANK_RUNS.sub("\n\n", "\n".join(lines)).strip("\n")


CLASSIFY_ID = "classify-v2"

CLASSIFY_PROMPT = """\
You are copying information from a medical document. Do not interpret anything.
Decide whether this document is a blood or urine laboratory result report. Answer "lab_result" only if it is a table of test results from a clinical lab. Answer "other" for anything else (imaging, visit notes, referrals, bills). Answer "unknown" if you cannot tell.
Copy the patient name, the service or collection date, and the lab or facility name exactly as printed. If one is not printed, use null. Do not reformat dates.
The patient is the person the tests were done on. Never use the name of the doctor or physician who ordered the tests (it is printed near words such as Physician, Doctor, Dr., Medico, Referido), and never use an address.
Reply with one JSON object only, with exactly these keys:
{"doc_type": "lab_result" or "other" or "unknown", "patient_name": string or null, "service_date": string or null, "source_name": string or null}"""


def classify_message(page_count: int, first_page_text: str) -> str:
    return (f"The document has {page_count} page(s).\n"
            f"Text of page 1:\n\n{compact(first_page_text)}")


LAB_PAGE_ID = "lab-page-v2"

LAB_PAGE_PROMPT = """\
You are copying lab results from one page of a report. Do not interpret anything.
For each test result on this page, copy exactly as printed: the test name, the result value, the unit, the reference range, and the flag. Use null for anything not printed on that row. Copy a flag only if the lab printed it on the row; never decide one yourself.
A flag is a letter or word printed on the row, such as H, L, HI, LO, Alto or Bajo. A bar or bracket graphic such as [ * ] is not a flag: use null for it.
Many labs join the test name to the unit with a line of dots. Copy the test name without those dots.
Do not translate, convert units, reformat numbers, or add tests that are not on the page. If the page has no test results, return an empty list.
Reply with one JSON object only, with exactly this shape, every value a string or null:
{"rows": [{"test_name": string, "value": string, "unit": string or null, "reference_range": string or null, "flag": string or null}]}"""


def lab_page_message(page_number: int, page_text: str) -> str:
    return f"Text of page {page_number}:\n\n{compact(page_text)}"
