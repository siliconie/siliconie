"""What assays tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("assays.recorded")
class Recorded:
    assay: UUID
    container: UUID
    subject_type: str
    subject: UUID | None
    source: str


@event("assays.checked")
class Checked:
    assay: UUID
    container: UUID
    recorded_by: UUID | None
    subject_label: str


EVENTS = [Recorded, Checked]
