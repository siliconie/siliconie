"""Where gradebook is installed: final marks can be sent to a gradebook assessment, as the subject's teacher."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from django.utils.translation import gettext_lazy as _

from siliconie.gradebook.interface import api as gradebook
from siliconie.kernel import plugin

from ..application.ports import Destination
from ..domain.errors import Refused


@plugin("gradebook", default=True)
class Assessments(Destination):
    key = "gradebook.assessment"
    label = _("Gradebook assessment")

    def describe(self, place: UUID, key: UUID) -> dict[str, Any] | None:
        found = gradebook.assessment(place, key)
        if found is None:
            return None
        return {"label": found["name"], "out_of": found["out_of"], "students": gradebook.students(place, key)}

    def send(self, ctx: Any, key: UUID, rows: list[dict[str, Any]]) -> None:
        try:
            gradebook.mark(ctx, key, rows)
        except gradebook.Unavailable:
            raise Refused("gradebook_wont_take_marks") from None


PLUGINS = [Assessments]
LISTENERS: list[Any] = []
