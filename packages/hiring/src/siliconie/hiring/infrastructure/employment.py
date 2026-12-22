"""Where employment is installed, someone hired with an account is taken on in the opening's position, as by
``employment.hire``: only when the person hiring may hire there."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.employment.interface import api as employment
from siliconie.kernel import plugin
from siliconie.kernel.client import allowed

from ..application.ports import Hirer

HIRE = "employment.manage"


@plugin("hiring_employment", default=True)
class TakeOn(Hirer):
    def hire(self, ctx: Any, person: UUID, position: UUID | None, start_on: date | None) -> bool:
        if position is None or employment.employed(ctx.container.id, person) or not allowed(ctx, HIRE):
            return False
        employment.hire(ctx, person, position, start_on)
        return True


PLUGINS = [TakeOn]
LISTENERS: list[Any] = []
