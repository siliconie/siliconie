"""Telling academics which classes and subjects have assessments, so they are not removed."""
from __future__ import annotations

from uuid import UUID

from siliconie.academics.interface.api import Uses
from siliconie.kernel import plugin

from . import models as m


@plugin("gradebook", default=True)
class Holds(Uses):
    def class_used(self, class_id: UUID) -> bool:
        return m.Assessment.objects.filter(class_id=class_id).exists()

    def subject_used(self, subject: UUID) -> bool:
        return m.Assessment.objects.filter(subject_id=subject).exists()
