"""Storage's events. They carry ids, never a file's name or bytes."""
from uuid import UUID

from siliconie.kernel import event


@event("storage.file.stored")
class FileStored:
    file: UUID
    container: UUID
    purpose: str
    size: int


@event("storage.file.deleted")
class FileDeleted:
    file: UUID
    container: UUID
    purpose: str


ALL = [FileStored, FileDeleted]
