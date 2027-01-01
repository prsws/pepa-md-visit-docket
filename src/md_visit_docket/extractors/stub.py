"""StubExtractor: document types v1 does not transcribe. No model call."""
from md_visit_docket.extractors.base import ExtractResult

STATUS_NOT_IN_V1 = "Not transcribed in v1: not a blood or urine lab result"


class StubExtractor:
    def extract(self, doc, client, asking=None) -> ExtractResult:
        return ExtractResult(status=STATUS_NOT_IN_V1)
