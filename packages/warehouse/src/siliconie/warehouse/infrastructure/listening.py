"""What the warehouse does when other packages say something: goods leave bond when customs clears them."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, on

from ..application import stock


@on("customs.declaration.cleared")
def declaration_cleared(ctx: Context, event: Any) -> None:
    stock.cleared(event.declaration)


LISTENERS = [declaration_cleared]
