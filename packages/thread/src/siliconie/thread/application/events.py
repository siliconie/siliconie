"""Thread's events, each emitted in the thread's place once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("thread.created")
class ThreadCreated:
    thread: UUID
    container: UUID
    kind: str
    created_by: UUID | None = None
    subject_type: str = ""
    subject_id: str = ""


@event("thread.message.sent")
class MessageSent:
    """A message was posted: by a person (``sender``), or by the thread or its subject's package (``kind``
    system, no sender). ``preview`` is the start of its text."""

    thread: UUID
    message: UUID
    container: UUID
    seq: int
    kind: str
    sender: UUID | None = None
    preview: str = ""
    attachments: int = 0


@event("thread.message.edited")
class MessageEdited:
    thread: UUID
    message: UUID
    container: UUID
    sender: UUID


@event("thread.message.deleted")
class MessageDeleted:
    thread: UUID
    message: UUID
    container: UUID
    sender: UUID | None
    deleted_by: UUID


@event("thread.participant.changed")
class ParticipantChanged:
    """Someone joined, was added, left, was removed, or had their role changed (``change``)."""

    thread: UUID
    container: UUID
    person: UUID
    change: str
    by: UUID | None = None
    role: str = ""


ALL = [ThreadCreated, MessageSent, MessageEdited, MessageDeleted, ParticipantChanged]
