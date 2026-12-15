"""What other packages may use of the warehouse.

    from siliconie.warehouse.interface import api as warehouse

    warehouse.stock(client_place)   # its goods in warehouses
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from . import shapes


def stock(client: UUID, warehouse: UUID | None = None) -> list[dict[str, Any]]:
    return [shapes.lot(x) for x in store().lots.of_client(client, warehouse)]
