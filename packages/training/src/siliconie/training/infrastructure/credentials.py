"""Where credentials is installed, passing a course with a certificate keeps one for the person, with its expiry."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.credentials.interface import api as credentials
from siliconie.kernel import plugin

from ..application.ports import Certificates


@plugin("training_certificates", default=True)
class Records(Certificates):
    def issue(self, ctx: Any, person: UUID, given: dict[str, Any], kind: Any) -> UUID | None:
        return credentials.issue(ctx, person, given, kind=kind)


PLUGINS = [Records]
LISTENERS: list[Any] = []
