"""Telling academics which classes have registers, so they are not removed."""
from __future__ import annotations

from uuid import UUID

from siliconie.academics.interface.api import Uses
from siliconie.kernel import plugin

from . import models as m


@plugin("registers", default=True)
class Holds(Uses):
    def class_used(self, class_id: UUID) -> bool:
        return m.Register.objects.filter(class_id=class_id).exists()
