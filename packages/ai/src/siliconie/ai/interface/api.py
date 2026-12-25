"""For other packages: ask AI for help on behalf of the person calling, with the same switches, agreement and
limits as ``ai.ask``. Give only text the person may read. Raises the kernel's Conflict or Invalid as the operation
would."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context

from ..application import helping
from ..application.ports import Answer, Ask, NotSetUp, Provider, Unavailable, refusals
from . import shapes

__all__ = ["Answer", "Ask", "NotSetUp", "Provider", "Unavailable", "allowed", "ask"]


def ask(ctx: Context, task: str, text: str = "", *, instruction: str = "", language: str = "",
        labels: list[str] | None = None, subject_kind: str = "", subject_id: str = "",
        images: list[tuple[str, bytes]] | None = None) -> dict[str, Any]:
    """``images`` go with the task ``read``: [(content type, bytes)], at most five of 5 MB each."""
    with refusals():
        return shapes.draft(helping.ask(ctx, {"task": task, "text": text, "instruction": instruction,
                                              "language": language, "labels": labels or [], "images": images or [],
                                              "subject_kind": subject_kind, "subject_id": subject_id}))


def allowed(ctx: Context) -> list[str]:
    """The tasks this place allows; empty when AI is off here."""
    return helping.allowed_tasks(ctx)
