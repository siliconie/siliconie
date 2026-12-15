"""What customs tells other packages, once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("customs.declaration.cleared")
class DeclarationCleared:
    """Customs let the goods go. A warehouse holding them in bond lets them out."""

    declaration: UUID
    place: UUID  # the clearing agent
    client: UUID
    direction: str
    entry_number: str
    subject_type: str = ""
    subject_id: str = ""


EVENTS = [DeclarationCleared]
