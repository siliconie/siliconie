"""The kernel's built-in implementations of its own contracts. Each can be replaced by a plug-in."""
from __future__ import annotations

from django.utils.translation import gettext_lazy as _

import datetime as dt
import hashlib
import threading
import time
from collections import deque
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils import timezone

from .audit import AuditEntry
from .context import Context, bind
from .contracts import AuditSink, Cache, EventBus, IdempotencyStore, RateLimiter, plugin
from .errors import Conflict
from .ids import new_id
from .refs import SYSTEM, SYSTEM_CONTAINER, ContainerRef
from .schema import canonical


# Audit --------------------------------------------------------------------------------------------------------

def _entry_hash(prev: str, seq: int, record: dict[str, Any]) -> str:
    return hashlib.sha256(f"{prev}|{seq}|{canonical(record)}".encode()).hexdigest()


def _hashed_fields(r: Any) -> dict[str, Any]:
    return {
        "id": r.id, "chain": r.chain, "at": r.at.astimezone(dt.UTC), "operation": r.operation, "outcome": r.outcome,
        "code": r.code, "request_id": r.request_id, "channel": r.channel, "audience": r.audience,
        "actor_id": r.actor_id, "actor_kind": r.actor_kind, "container_id": r.container_id,
        "resource_type": r.resource_type, "resource_id": r.resource_id, "decided_by": r.decided_by,
        "changed": list(r.changed),
    }


@plugin("database", default=True)
class DatabaseAuditSink(AuditSink):
    """Audit entries in an append-only table. Each entry carries the hash of the one before it in its chain, so a
    missing or changed entry is detected by ``verify``."""

    def write(self, entry: AuditEntry) -> None:
        from .models import AuditChain, AuditRecord

        with transaction.atomic():
            AuditChain.objects.get_or_create(key=entry.chain)
            chain = AuditChain.objects.select_for_update().get(key=entry.chain)
            seq = chain.length + 1
            record = AuditRecord(
                id=entry.id, chain=entry.chain, seq=seq, at=entry.at, operation=entry.operation,
                outcome=entry.outcome, code=entry.code, request_id=entry.request_id, channel=entry.channel,
                audience=entry.audience,
                actor_id=entry.actor_id, actor_kind=entry.actor_kind, container_id=entry.container_id,
                resource_type=entry.resource_type, resource_id=entry.resource_id, decided_by=entry.decided_by,
                changed=list(entry.changed), prev_hash=chain.head)
            record.hash = _entry_hash(chain.head, seq, _hashed_fields(record))
            record.save(force_insert=True)
            chain.head, chain.length = record.hash, seq
            chain.save(update_fields=["head", "length"])

    def verify(self, chain: UUID) -> bool:
        from .models import AuditChain, AuditRecord

        head = AuditChain.objects.filter(key=chain).first()
        prev, expected = "", 1
        for r in AuditRecord.objects.filter(chain=chain).order_by("seq").iterator():
            if r.seq != expected or r.prev_hash != prev:
                return False
            # Read back through the database's own types, as written.
            if _entry_hash(prev, r.seq, _hashed_fields(r)) != r.hash:
                return False
            prev, expected = r.hash, expected + 1
        if head is None:
            return expected == 1
        return head.head == prev and head.length == expected - 1


# Events -------------------------------------------------------------------------------------------------------

def _deliver_after_commit() -> bool:
    from django.conf import settings

    return getattr(settings, "SILICONIE", {}).get("events", "on_commit") == "on_commit"


@plugin("database", default=True)
class DatabaseEventBus(EventBus):
    """Events in an outbox table, written in the command's transaction. Pending events are delivered after each
    commit, or by a relay (``SILICONIE = {"events": "relay"}`` and ``manage.py siliconie_relay``)."""

    def publish(self, ctx: Context, name: str, version: int, payload: dict[str, Any]) -> UUID:
        from .models import OutboxEvent

        event_id = new_id()
        OutboxEvent.objects.create(
            id=event_id, name=name, version=version, container_id=ctx.container.id, actor_id=ctx.actor.id,
            actor_kind=ctx.actor.kind, request_id=ctx.request_id, payload=payload, created_at=timezone.now())
        if _deliver_after_commit():
            transaction.on_commit(lambda: self.deliver())
        return event_id

    def deliver(self, limit: int = 100) -> int:
        from .models import OutboxEvent

        done = 0
        with transaction.atomic():
            pending = list(OutboxEvent.objects.select_for_update(skip_locked=True)
                           .filter(completed_at__isnull=True).order_by("id")[:limit])
            for ev in pending:
                if self._deliver_one(ev):
                    ev.completed_at = timezone.now()
                    ev.save(update_fields=["completed_at"])
                    done += 1
        return done

    def _deliver_one(self, ev: Any) -> bool:
        from .contracts import registry
        from .events import events, listener_id
        from .models import ListenerDelivery
        from .pipeline import isolate
        from .schema import load

        cls = events.type(ev.name)
        listeners = events.listeners(ev.name)
        if cls is None or not listeners:
            return True
        if ev.container_id == SYSTEM_CONTAINER:  # made by maintenance code before any container mattered
            container = ContainerRef(SYSTEM_CONTAINER, "system", (SYSTEM_CONTAINER,), SYSTEM_CONTAINER)
        else:
            container = registry.one("kernel.container_directory").resolve(ev.container_id)
        if container is None:
            return False  # try again later; the container may not be visible yet
        ctx = Context(actor=SYSTEM, container=container, request_id=ev.request_id or new_id(),
                      now=timezone.now(), channel="event", operation=ev.name)
        complete = True
        for fn in listeners:
            lid = listener_id(fn)
            progress, _created = ListenerDelivery.objects.get_or_create(event=ev, listener=lid)
            if progress.delivered_at is not None:
                continue
            progress.attempts += 1
            try:
                with transaction.atomic(), bind(ctx):
                    isolate(ctx)
                    fn(ctx, load(cls, ev.payload))
            except Exception as exc:  # a failing listener is retried later; others still run
                progress.last_error = f"{type(exc).__name__}"[:300]
                progress.save(update_fields=["attempts", "last_error"])
                complete = False
                continue
            progress.delivered_at = timezone.now()
            progress.last_error = ""
            progress.save(update_fields=["attempts", "delivered_at", "last_error"])
        return complete


# Idempotency --------------------------------------------------------------------------------------------------

@plugin("database", default=True)
class DatabaseIdempotencyStore(IdempotencyStore):
    def recall(self, ctx: Context, key: str, operation: str, fingerprint: str) -> Any | None:
        from .models import IdempotencyRecord

        found = IdempotencyRecord.objects.filter(actor_id=ctx.actor.id, container_id=ctx.container.id,
                                                 key=key).first()
        if found is None:
            return None
        if found.operation != operation or found.fingerprint != fingerprint:
            raise Conflict(_("This idempotency key was already used for a different request."),
                           code="idempotency_key_reused")
        return {"response": found.response}

    def remember(self, ctx: Context, key: str, operation: str, fingerprint: str, response: Any) -> None:
        from .models import IdempotencyRecord

        try:
            with transaction.atomic():
                IdempotencyRecord.objects.create(
                    actor_id=ctx.actor.id, container_id=ctx.container.id, key=key, operation=operation,
                    fingerprint=fingerprint, response=response, created_at=timezone.now())
        except IntegrityError:
            raise Conflict(_("This request is already being processed."), code="idempotency_key_in_use") from None


# Cache --------------------------------------------------------------------------------------------------------

@plugin("django", default=True)
class DjangoCache(Cache):
    """Django's cache framework: in-process memory by default, Redis or Memcached through Django's CACHES."""

    prefix = "siliconie:"

    def _cache(self):
        from django.conf import settings
        from django.core.cache import caches

        return caches[getattr(settings, "SILICONIE", {}).get("cache", "default")]

    def get(self, key: str) -> Any | None:
        return self._cache().get(self.prefix + key)

    def set(self, key: str, value: Any, seconds: int) -> None:
        self._cache().set(self.prefix + key, value, seconds)

    def delete(self, key: str) -> None:
        self._cache().delete(self.prefix + key)

    def incr(self, key: str) -> int:
        cache = self._cache()
        if cache.add(self.prefix + key, 1, None):
            return 1
        try:
            return cache.incr(self.prefix + key)
        except ValueError:  # evicted between add and incr
            cache.set(self.prefix + key, 1, None)
            return 1

    def clear(self) -> None:
        self._cache().clear()


def cache_key(container: Any, *parts: Any) -> str:
    """A cache key for container data: the container's id comes first, so one container's entries can never be
    read under another's key."""
    cid = getattr(container, "id", container)
    return ":".join([str(cid), *(str(p) for p in parts)])


# Rate limits --------------------------------------------------------------------------------------------------

@plugin("memory", default=True)
class MemoryRateLimiter(RateLimiter):
    """Counts in this process's memory. Use a shared store (such as Redis) when running several processes."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, seconds: int) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - seconds:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
