"""LabExtractor. M2 placeholder: lab extraction is built in M3. No model call."""
from md_visit_docket.extractors.base import ExtractResult

STATUS_LAB_PENDING = "Not transcribed: lab extraction not built yet (M2)"


class LabExtractor:
    def extract(self, doc, client) -> ExtractResult:
        return ExtractResult(status=STATUS_LAB_PENDING)
