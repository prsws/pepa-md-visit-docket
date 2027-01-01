"""StubExtractor: document types v1 does not transcribe. No model call."""
from md_visit_docket.codes import status
from md_visit_docket.extractors.base import ExtractResult


class StubExtractor:
    def extract(self, doc, client, asking=None) -> ExtractResult:
        return ExtractResult(status("not_in_v1"))
