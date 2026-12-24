"""Telling academics which years, terms and classes have students in them, so they are not removed."""
from __future__ import annotations

from uuid import UUID

from siliconie.academics.interface.api import Uses
from siliconie.kernel import plugin

from . import models as m


@plugin("enrolment", default=True)
class Holds(Uses):
    def period_used(self, period: UUID) -> bool:
        return m.Placement.objects.filter(period_id=period).exists() or m.Enrolment.objects.filter(
            period_id=period).exists()

    def class_used(self, class_id: UUID) -> bool:
        return m.Placement.objects.filter(class_id=class_id).exists()
