"""Assays. An assay is what a sample was found to hold: gold 12.4 g/t, moisture 11 %, aflatoxin 2 ppb. It is about
something (a lot of ore, a bag of maize, a borehole) and never claims more than is true: "declared" is the holder's
own statement; "lab" means a laboratory's report is attached, which the platform hasn't checked. Someone other than
whoever recorded it can mark it checked, against the report or a sample of their own. An assay is never edited:
a wrong one is withdrawn, with a reason, and recorded again."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

DECLARED, LAB = "declared", "lab"
SOURCES = (DECLARED, LAB)
RECORDED, WITHDRAWN = "recorded", "withdrawn"
MOST_RESULTS = 60


@dataclass
class Assay:
    id: UUID
    container_id: UUID
    subject_type: str  # such as lots.lot; "" when it's about nothing kept here
    subject_id: UUID | None
    subject_label: str
    source: str
    results: list[dict] = field(default_factory=list)  # [{"name", "value", "unit"}]
    lab_name: str = ""
    sample_ref: str = ""
    sampled_on: date | None = None
    reported_on: date | None = None
    report_file: str = ""  # a file kept by storage
    notes: str = ""
    status: str = RECORDED
    recorded_by: UUID | None = None
    checked_by: UUID | None = None
    checked_at: datetime | None = None
    check_note: str = ""
    withdrawn_reason: str = ""
    created_at: datetime | None = None
