"""What every extractor returns."""
from dataclasses import dataclass, field


@dataclass
class ExtractResult:
    status: str
    rows: list = field(default_factory=list)      # results, in page order
    rejected: list = field(default_factory=list)  # docket.RejectedItem
