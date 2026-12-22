"""A place made directly under the platform by someone a code brought is referred to the platform's fee program."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on

from ..application import fees


@on("container.created")
def created(ctx: Context, event: Any) -> None:
    fees.place_made(ctx, event.container, event.parent, event.creator)


LISTENERS = [created]
