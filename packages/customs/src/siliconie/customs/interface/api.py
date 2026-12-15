"""What other packages may use of customs.

    from siliconie.customs.interface import api as customs

    customs.declaration(declaration_id)   # as the agent sees it, or None
    customs.cleared(declaration_id)       # whether customs let the goods go
"""
from __future__ import annotations

from typing import Any

from ..application import declarations
from ..application.ports import DECLARATION  # noqa: F401
from ..domain import entities as e
from . import shapes


def declaration(declaration_id: Any) -> dict[str, Any] | None:
    try:
        return shapes.declaration(declarations.get(declaration_id))
    except Exception:
        return None


def cleared(declaration_id: Any) -> bool:
    found = declaration(declaration_id)
    return found is not None and found["status"] == e.CLEARED
