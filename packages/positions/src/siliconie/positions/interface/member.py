"""The organisation chart for a place's members (``member``): who holds which position and who reports to whom,
without roles, cost centres or successors."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, query

from . import shapes

MEMBER = ["member"]
SEE = "positions.chart"
PERMISSIONS = [SEE]


@query("positions.chart.view", permission=SEE, audiences=MEMBER)
def chart_view(ctx: Context) -> dict[str, Any]:
    return {"items": shapes.chart(ctx.container.id, private=False)}


OPERATIONS = [chart_view]
