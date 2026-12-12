"""Digital goods: what each buyer gets, and handing it over.

A DELIVERABLE is a stored file (kept privately, ``inventory.deliverable``), an access link, or a pool of licence keys.
Delivering a sale gives the buyer one GRANT for each deliverable of the item (or of the variant sold), once for each
sale's reference; a pool gives one key, never the same twice. A grant may limit downloads and last some days. A
refund may revoke what a sale handed over.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .items import find, variant
from .ports import now, refusals, require_entitled, store

FILE_PURPOSE = "inventory.deliverable"
FILE_LIMITS = (500, [])
MAX_KEYS = 1000


def upload(ctx: Context, name: str, content_type: str, size: int) -> tuple[dict, dict]:
    from siliconie.storage.interface import api as storage

    require_entitled(ctx)
    return storage.start(ctx, name, content_type, size, purpose=FILE_PURPOSE, person=ctx.actor.id,
                         default=FILE_LIMITS)


def deliverable(ctx: Context, deliverable_id: UUID) -> e.Deliverable:
    found = store().deliverables.get(deliverable_id)
    if found is None or found.container_id != ctx.container.id:
        raise NotFound(code="deliverable_not_found")
    return found


def create(ctx: Context, item_id: UUID, given: dict[str, Any]) -> e.Deliverable:
    from siliconie.storage.interface import api as storage

    require_entitled(ctx)
    item = find(ctx, item_id)
    kind = given.get("kind")
    if kind not in e.DELIVERABLE_KINDS:
        raise Invalid(fields={"kind": "invalid"})
    found = e.Deliverable(id=new_id(), item_id=item.id, container_id=item.container_id, kind=kind,
                          position=len(store().deliverables.of(item.id)))
    with refusals():
        found.label = rules.text(given.get("label"), "label", 120)
        if kind == e.LINK:
            found.url = rules.url(given.get("url"))
    if given.get("variant"):
        v = variant(ctx, given["variant"])
        if v.item_id != item.id:
            raise Invalid(fields={"variant": "not_found"})
        found.variant_id = v.id
    if kind == e.FILE:
        try:
            fid = UUID(str(given.get("file")))
        except ValueError:
            raise Invalid(fields={"file": "required"}) from None
        f = storage.file(ctx, fid)
        if f is None or f["purpose"] != FILE_PURPOSE or f["status"] != "ready":
            raise Invalid(fields={"file": "not_found"})
        found.file_id = fid
    for key in ("downloads", "days"):
        raw = given.get(key)
        if raw not in (None, ""):
            if isinstance(raw, bool) or not str(raw).isdigit() or not 1 <= int(raw) <= 100000:
                raise Invalid(fields={key: "invalid"})
            setattr(found, key, int(raw))
    store().deliverables.add(found)
    return found


def remove(ctx: Context, deliverable_id: UUID) -> None:
    """Remove a deliverable; what buyers already got stays theirs, and keys not handed out go."""
    store().deliverables.delete(deliverable(ctx, deliverable_id).id)


def add_keys(ctx: Context, deliverable_id: UUID, values: Any) -> int:
    """Add licence keys to a pool; a key already there is skipped. Answers how many were added."""
    d = deliverable(ctx, deliverable_id)
    if d.kind != e.KEYS:
        raise Conflict(code="not_a_key_pool")
    if not isinstance(values, list) or not values or len(values) > MAX_KEYS:
        raise Invalid(fields={"keys": "too_many" if isinstance(values, list) and values else "invalid"})
    at = now()
    keys = []
    for i, v in enumerate(values):
        with refusals():
            value = rules.text(v, "keys", 500, required=True)
        # each a moment apart, so keys go out in the order given
        keys.append(e.Key(id=new_id(), deliverable_id=d.id, container_id=d.container_id, value=value,
                          created_at=at + timedelta(microseconds=i)))
    return store().keys.add_many(keys)


def deliver(ctx: Context, variant_id: UUID, person: UUID, reference: str) -> list[e.Grant]:
    """Hand a buyer what a sold variant's item delivers, once for ``reference``."""
    s = store()
    v = s.variants.get(variant_id)
    item = s.items.get(v.item_id) if v is not None else None
    if v is None or item is None or v.container_id != ctx.container.id:
        raise NotFound(code="variant_not_found")
    if not reference or len(reference) > 80:
        raise Invalid(fields={"reference": "invalid"})
    had = {g.deliverable_id: g for g in s.grants.of_reference(ctx.container.id, reference)}
    wanted = [d for d in s.deliverables.of(item.id) if d.variant_id in (None, v.id)]
    keys: dict[UUID, e.Key] = {}
    for d in wanted:  # take every key first, so nothing is handed out when a pool is empty
        if d.kind == e.KEYS and d.id not in had:
            key = s.keys.take(d.id)
            if key is None:
                raise Conflict(code="keys_run_out")
            keys[d.id] = key
    out: list[e.Grant] = []
    at = now()
    for d in wanted:
        if d.id in had:
            out.append(had[d.id])
            continue
        g = e.Grant(id=new_id(), deliverable_id=d.id, item_id=item.id, container_id=item.container_id,
                    person=person, reference=reference, created_at=at,
                    expires_at=at + timedelta(days=d.days) if d.days else None)
        if d.id in keys:
            g.key_id = keys[d.id].id
        s.grants.add(g)
        if d.id in keys:
            keys[d.id].grant_id = g.id
            s.keys.save(keys[d.id])
        ctx.emit(ev.Delivered(grant=g.id, item=item.id, container=item.container_id, person=person,
                              reference=reference, kind=d.kind))
        out.append(g)
    return out


def revoke(ctx: Context, reference: str) -> int:
    """Take back what a sale handed over, such as after a refund. Keys handed out are not given to anyone else."""
    s = store()
    gone = 0
    for g in s.grants.of_reference(ctx.container.id, reference):
        if not g.revoked:
            g.revoked = True
            s.grants.save(g)
            gone += 1
    return gone


def mine(ctx: Context, before: str | None, limit: int) -> list[e.Grant]:
    return store().grants.page(ctx.actor.id, before, limit)


def open_grant(ctx: Context, grant_id: UUID) -> dict[str, Any]:
    """What a buyer's grant gives now: a short-lived link to the file (counting a download), the access link, or
    the key."""
    from siliconie.storage.interface import api as storage

    s = store()
    g = s.grants.get(grant_id)
    if g is None or g.person != ctx.actor.id or g.revoked:
        raise NotFound(code="grant_not_found")
    if g.expires_at is not None and g.expires_at <= now():
        raise Conflict(code="grant_expired")
    d = s.deliverables.get(g.deliverable_id)
    if d is None and g.key_id is None:
        raise NotFound(code="grant_not_found")
    kind = d.kind if d is not None else e.KEYS
    out: dict[str, Any] = {"kind": kind, "label": d.label if d else "", "expires_at": g.expires_at}
    if kind == e.KEYS:
        key = s.keys.get(g.key_id) if g.key_id else None
        if key is None:
            raise NotFound(code="grant_not_found")
        out["key"] = key.value
    elif kind == e.LINK:
        out["url"] = d.url
    else:
        if d.downloads is not None and g.downloads >= d.downloads:
            raise Conflict(code="downloads_used_up")
        with system_context(g.container_id) as there:
            link = storage.link(there, d.file_id, download=True)
        g.downloads += 1
        s.grants.save(g)
        out.update({"url": link["url"], "link_expires_at": link.get("expires_at"),
                    "downloads_left": None if d.downloads is None else d.downloads - g.downloads})
    return out
