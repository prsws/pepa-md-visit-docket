"""Prompt texts, each with an id recorded in the docket footer (spec section 9).

A prompt's text never changes under the same id. A new wording gets a new id.
"""

CLASSIFY_ID = "classify-v1"

CLASSIFY_PROMPT = """\
You are copying information from a medical document. Do not interpret anything.
Decide whether this document is a blood or urine laboratory result report. Answer "lab_result" only if it is a table of test results from a clinical lab. Answer "other" for anything else (imaging, visit notes, referrals, bills). Answer "unknown" if you cannot tell.
Copy the patient name, the service or collection date, and the lab or facility name exactly as printed. If one is not printed, use null. Do not reformat dates.
Reply with one JSON object only, with exactly these keys:
{"doc_type": "lab_result" or "other" or "unknown", "patient_name": string or null, "service_date": string or null, "source_name": string or null}"""


def classify_message(page_count: int, first_page_text: str) -> str:
    return (f"The document has {page_count} page(s).\n"
            f"Text of page 1:\n\n{first_page_text}")
