"""Reading what the kernel keeps: the audit trail, the events in the outbox, and the job queue.

Staff at the platform see every container's entries; a container's managers see only their own container's audit
entries. Events and jobs are the platform's machinery, so only platform staff see them, and may cancel a waiting job
or run a dead one again. Newest first everywhere.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .client import Page, page_of
from .context import Context
from .errors import Conflict, Invalid, NotFound
from .operations import command, query

ADMIN = ("platform", "manage")
PLATFORM = ("platform",)
OUTCOMES = ("ok", "refused", "failed")
JOB_STATUSES = ("queued", "running", "done", "dead", "cancelled")


def _uuid(value: str | None, field: str) -> UUID | None:
    if not value:
        return None
    try:
        return UUID(str(value))
    except ValueError:
        raise Invalid(fields={field: "uuid_expected"}) from None


def _newest_first(rows: Any):
    """A ``page_of`` fetch that walks ``rows`` from the newest id down."""

    def fetch(after: str | None, limit: int) -> list[Any]:
        return list((rows.filter(id__lt=after) if after else rows).order_by("-id")[:limit])

    return fetch


def _iso(at: datetime | None) -> str | None:
    return at.isoformat() if at else None


# Audit --------------------------------------------------------------------------------------------------------

@dataclass
class ListAudit(Page):
    container: str = ""  # platform staff only; managers always see their own container
    actor: str = ""
    operation: str = ""  # the start of an operation name, such as "identity.person"
    outcome: str = ""
    resource: str = ""  # a resource id


def _audit(r: Any) -> dict[str, Any]:
    return {"id": str(r.id), "at": _iso(r.at), "operation": r.operation, "outcome": r.outcome, "code": r.code,
            "request_id": str(r.request_id), "channel": r.channel, "audience": r.audience,
            "actor": str(r.actor_id) if r.actor_id else None, "actor_kind": r.actor_kind,
            "container": str(r.container_id) if r.container_id else None, "resource_type": r.resource_type,
            "resource": r.resource_id, "decided_by": r.decided_by, "changed": list(r.changed or [])}


@query("kernel.audit.list", permission="kernel.audit.read", audiences=ADMIN)
def list_audit(ctx: Context, data: ListAudit) -> dict[str, Any]:
    from .models import AuditRecord

    rows = AuditRecord.objects.all()
    if ctx.container.is_root:
        where = _uuid(data.container, "container")
        if where is not None:
            rows = rows.filter(container_id=where)
    else:
        rows = rows.filter(container_id=ctx.container.id)
    actor = _uuid(data.actor, "actor")
    if actor is not None:
        rows = rows.filter(actor_id=actor)
    if data.operation:
        rows = rows.filter(operation__startswith=data.operation.strip())
    if data.outcome:
        if data.outcome not in OUTCOMES:
            raise Invalid(fields={"outcome": "unknown_outcome"})
        rows = rows.filter(outcome=data.outcome)
    if data.resource:
        rows = rows.filter(resource_id=data.resource.strip())
    return page_of(ctx, _newest_first(rows), data, _audit)


# Events -------------------------------------------------------------------------------------------------------

@dataclass
class ListEvents(Page):
    name: str = ""  # the start of an event name, such as "container."
    container: str = ""
    pending: bool = False  # only events some listener has not handled yet


def _event(e: Any) -> dict[str, Any]:
    return {"id": str(e.id), "name": e.name, "version": e.version, "container": str(e.container_id),
            "actor": str(e.actor_id) if e.actor_id else None, "actor_kind": e.actor_kind,
            "request_id": str(e.request_id) if e.request_id else None, "payload": e.payload,
            "created_at": _iso(e.created_at), "completed_at": _iso(e.completed_at),
            "deliveries": [{"listener": d.listener, "attempts": d.attempts, "delivered_at": _iso(d.delivered_at),
                            "last_error": d.last_error} for d in e.deliveries.all()]}


@query("kernel.events.list", permission="kernel.events.read", audiences=PLATFORM)
def list_events(ctx: Context, data: ListEvents) -> dict[str, Any]:
    from .models import OutboxEvent

    rows = OutboxEvent.objects.prefetch_related("deliveries")
    if data.name:
        rows = rows.filter(name__startswith=data.name.strip())
    where = _uuid(data.container, "container")
    if where is not None:
        rows = rows.filter(container_id=where)
    if data.pending:
        rows = rows.filter(completed_at__isnull=True)
    return page_of(ctx, _newest_first(rows), data, _event)


# Jobs ---------------------------------------------------------------------------------------------------------

@dataclass
class ListJobs(Page):
    status: str = ""
    operation: str = ""


@dataclass
class OneJob:
    id: str


def _job(j: Any) -> dict[str, Any]:
    return {"id": str(j.id), "operation": j.operation, "container": str(j.container_id), "status": j.status,
            "run_at": _iso(j.run_at), "attempts": j.attempts, "max_attempts": j.max_attempts,
            "every_seconds": j.every_seconds, "key": j.key, "last_error": j.last_error,
            "created_at": _iso(j.created_at), "started_at": _iso(j.started_at),
            "finished_at": _iso(j.finished_at)}


@query("kernel.jobs.list", permission="kernel.jobs.read", audiences=PLATFORM)
def list_jobs(ctx: Context, data: ListJobs) -> dict[str, Any]:
    from .models import Job

    rows = Job.objects.all()
    if data.status:
        if data.status not in JOB_STATUSES:
            raise Invalid(fields={"status": "unknown_status"})
        rows = rows.filter(status=data.status)
    if data.operation:
        rows = rows.filter(operation__startswith=data.operation.strip())
    return page_of(ctx, _newest_first(rows), data, _job)


def _job_row(job_id: str):
    from .models import Job

    found = Job.objects.filter(id=_uuid(job_id, "id")).first()
    if found is None:
        raise NotFound(code="job_not_found")
    return found


@command("kernel.jobs.cancel", permission="kernel.jobs.manage", audiences=PLATFORM)
def cancel_job(ctx: Context, data: OneJob) -> dict[str, Any]:
    from .models import Job

    job = _job_row(data.id)
    if not Job.objects.filter(id=job.id, status="queued").update(status="cancelled"):
        raise Conflict(_("Only a waiting job can be cancelled."), code="job_not_waiting")
    ctx.changed("status", resource=job.id)
    job.refresh_from_db()
    return _job(job)


@command("kernel.jobs.retry", permission="kernel.jobs.manage", audiences=PLATFORM)
def retry_job(ctx: Context, data: OneJob) -> dict[str, Any]:
    from .models import Job

    job = _job_row(data.id)
    if not Job.objects.filter(id=job.id, status="dead").update(status="queued", attempts=0, last_error="",
                                                               run_at=timezone.now()):
        raise Conflict(_("Only a job that gave up can be run again."), code="job_not_dead")
    ctx.changed("status", resource=job.id)
    job.refresh_from_db()
    return _job(job)
