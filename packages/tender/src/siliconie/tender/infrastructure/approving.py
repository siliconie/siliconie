"""Plugs awards into approvals."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, plugin

from ..application.evaluating import AwardApproval
from ..application.ports import refusals


@plugin("tender_award", default=True)
class Awards(AwardApproval):
    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        with refusals():
            super().approved(ctx, subject_id, request)
