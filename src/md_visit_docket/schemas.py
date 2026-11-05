"""The fixed structures the model must fill (spec section 8).

Extra keys the model adds are ignored; missing or wrongly typed keys make the
reply invalid. Page numbers are added by the tool, never asked of the model.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _Reply(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Classification(_Reply):
    doc_type: Literal["lab_result", "other", "unknown"]
    patient_name: str | None
    service_date: str | None  # as printed, not reformatted
    source_name: str | None   # lab or facility, as printed


class LabRow(_Reply):
    test_name: str
    value: str                # string, as printed ("5.8", "<0.5", "Negativo")
    unit: str | None
    reference_range: str | None
    flag: str | None          # only if printed on the row


class LabPage(_Reply):
    rows: list[LabRow]        # may be empty
