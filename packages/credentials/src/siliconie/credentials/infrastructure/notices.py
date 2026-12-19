"""Telling people that a credential is about to expire, has expired, or was checked. Types start with
``credentials.``, so people can mute them."""
from __future__ import annotations

from typing import Any

from django.utils.formats import date_format
from django.utils.translation import gettext as _

from siliconie.kernel import Context, on
from siliconie.kernel.isolation import system_context
from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity
from siliconie.notifications.interface import api as notifications

from ..application import people
from ..application.ports import store
from ..domain import entities as e


def _title(record: e.Record) -> str:
    """With whose it is, for a member's that a place keeps."""
    if record.own or record.person_id is None:
        return record.title
    found = identity.actors([record.person_id]).get(record.person_id)
    return f"{record.title} ({found.display_name})" if found else record.title


def _tell(record: e.Record, kind: str, title: str, body: str = "") -> None:
    with system_context(record.container_id) as there:
        who = people.told(there, record)
        if who:
            notifications.notify(there, who, f"credentials.{kind}", title, body=body, container=record.container_id)


@on("credentials.record.expiring")
def expiring(ctx: Context, event: Any) -> None:
    record = store().records.get(event.record)
    if record is not None and record.expires_on is not None:
        _tell(record, "expiring", _("Renew soon: %(title)s") % {"title": _title(record)},
              _("It expires on %(day)s.") % {"day": date_format(record.expires_on, "j F Y")})


@on("credentials.record.expired")
def expired(ctx: Context, event: Any) -> None:
    record = store().records.get(event.record)
    if record is not None and record.expires_on is not None:
        _tell(record, "expired", _("Expired: %(title)s") % {"title": _title(record)},
              _("Its last day was %(day)s.") % {"day": date_format(record.expires_on, "j F Y")})


@on("credentials.record.checked")
def checked(ctx: Context, event: Any) -> None:
    record = store().records.get(event.record)
    if record is None:
        return
    found = [c for c in store().checks.of([record.id]) if c.container_id == event.container]
    place = containers.names([event.container]).get(event.container, "")
    title = _("%(place)s checked it: %(title)s") if event.passed else _("%(place)s did not accept: %(title)s")
    _tell(record, "checked", title % {"place": place, "title": _title(record)}, found[-1].note if found else "")


LISTENERS = [expiring, expired, checked]
