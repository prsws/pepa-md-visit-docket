"""The extractor registry (spec section 5, step 6).

Each document type maps to one extractor. An extractor gets the document, the
model client and a function to call with the number of each page it is about to
ask about, and returns an ExtractResult. Future extractors (imaging
reports, visit notes) register here without touching the rest.
"""
from md_visit_docket.extractors.base import ExtractResult
from md_visit_docket.extractors.lab import LabExtractor
from md_visit_docket.extractors.stub import StubExtractor

REGISTRY = {
    "lab_result": LabExtractor,
    "other": StubExtractor,
    "unknown": StubExtractor,
}

__all__ = ["ExtractResult", "REGISTRY", "extractor_for"]


def extractor_for(doc_type: str):
    return REGISTRY.get(doc_type, StubExtractor)()
