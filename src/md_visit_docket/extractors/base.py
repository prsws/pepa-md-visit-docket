"""What every extractor returns."""
from dataclasses import dataclass, field

from md_visit_docket.codes import Coded


@dataclass
class ExtractResult:
    status: Coded
    rows: list = field(default_factory=list)      # results, in page order
    rejected: list = field(default_factory=list)  # docket.RejectedItem
