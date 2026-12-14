"""Helpers for tests in packages built on identity.

    from siliconie.identity.testing import make_person

    p = make_person("Asha")             # an identity person row; its name lives on the actor base
    Identifier.objects.create(person=p, kind="email", value="asha@example.com", ...)
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from django.utils import timezone

from siliconie.actor.interface import api as actors
from siliconie.kernel.ids import new_id
from siliconie.kernel.isolation import system_context

from .infrastructure.models import Person


def make_person(display_name: str = "", *, created_at: datetime | None = None, status: str = "active",
                **own: Any) -> Person:
    """A person, made the way identity makes one: an actor of kind ``person``, then identity's own row with the
    same id. ``own`` takes identity's own fields (``locale``, ``time_zone``)."""
    at = created_at or timezone.now()
    person_id = new_id()
    with system_context():
        actors.create("person", display_name, actor_id=person_id, status=status, created_at=at)
    return Person.objects.create(id=person_id, created_at=at, **own)
