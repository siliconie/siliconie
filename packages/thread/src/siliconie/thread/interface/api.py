"""Thread for other packages.

    from siliconie.thread.interface import api as threads

    threads.note(ctx, "container.build", build_id, "returned", "Staff sent it back.")  # a note from your package
    threads.of_subject("container.build", build_id)  # the thread's id, or None
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..application import messages, threads


def of_subject(subject_type: str, subject_id: Any) -> UUID | None:
    found = threads.subject_thread(subject_type, subject_id)
    return None if found is None else found.id


def note(ctx: Context, subject_type: str, subject_id: Any, code: str, text: str,
         data: dict[str, Any] | None = None) -> UUID:
    """Post a note from your package in a subject's thread, making the thread when there is none yet. ``ctx`` is
    of someone who takes part, or the system. Answers the message's id."""
    thread = threads.subject_thread(subject_type, subject_id) or threads.open_subject(ctx, subject_type, subject_id)
    return messages.post_note(ctx, thread, code, text, data).id
