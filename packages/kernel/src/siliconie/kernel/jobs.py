"""Jobs: an operation run later, on a schedule, or again after a failure.

    from siliconie.kernel import jobs

    jobs.schedule("container.invitation.expire", {"id": str(inv.id)}, container=inv.container_id,
                  at=inv.expires_at, key=f"expire:{inv.id}")

A job runs its operation through the pipeline as the system actor, so it is authorized and audited like any
request. A refusal (forbidden, invalid, not found) will not change on retry, so the job stops at once; any other
failure is retried with growing delays and then stops in the dead list. ``manage.py siliconie_worker`` runs due
jobs and delivers events.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Mapping
from uuid import UUID

from .contracts import Contract, Mode, contract, plugin, registry
from .errors import ConfigurationError, KernelError, Limited
from .operations import operations

RETRY_BASE_SECONDS = 30
STUCK_AFTER = timedelta(minutes=15)


@dataclass(frozen=True)
class JobSpec:
    operation: str
    input: Mapping[str, Any]
    container: UUID
    run_at: datetime
    key: str = ""  # while a job with this key is waiting, scheduling the same key again returns it
    max_attempts: int = 5
    every: timedelta | None = None  # run again this long after each run


@contract
class JobQueue(Contract):
    name = "kernel.jobs"
    mode = Mode.ONE

    def enqueue(self, spec: JobSpec) -> UUID:
        raise NotImplementedError

    def run_due(self, limit: int = 20, only: tuple[str, ...] = (), skip: tuple[str, ...] = ()) -> int:
        """Run jobs whose time has come: of the operations starting with one of ``only`` when given, leaving out
        those starting with one of ``skip``. Returns how many ran."""
        raise NotImplementedError

    def cancel(self, job_id: UUID) -> bool:
        raise NotImplementedError


def schedule(operation: str, input: Mapping[str, Any] | None = None, *, container: UUID | str,
             at: datetime | None = None, key: str = "", max_attempts: int = 5, every: timedelta | None = None) -> UUID:
    from django.utils import timezone

    if operations.get(operation) is None:
        raise ConfigurationError(f"no installed package declares the operation {operation!r}")
    if every is not None and every < timedelta(minutes=1):
        raise ConfigurationError("a job repeats at most once a minute")
    spec = JobSpec(operation=operation, input=dict(input or {}), container=UUID(str(container)),
                   run_at=at or timezone.now(), key=key, max_attempts=max_attempts, every=every)
    return registry.one("kernel.jobs").enqueue(spec)


def run_due(limit: int = 20, only: tuple[str, ...] = (), skip: tuple[str, ...] = ()) -> int:
    """Run due jobs. A worker can keep to some operations (``only``) or leave some to others (``skip``), so slow
    work (calls to other people's servers) never holds up quick work (checking a payment)."""
    if only or skip:
        return registry.one("kernel.jobs").run_due(limit, only=tuple(only), skip=tuple(skip))
    return registry.one("kernel.jobs").run_due(limit)


@plugin("database", default=True)
class DatabaseJobQueue(JobQueue):
    """Jobs in a table, claimed with SKIP LOCKED so several workers can share it."""

    def enqueue(self, spec: JobSpec) -> UUID:
        from django.db import IntegrityError, transaction
        from django.utils import timezone

        from .ids import new_id
        from .models import Job

        if spec.key:
            waiting = Job.objects.filter(key=spec.key, status="queued").first()
            if waiting is not None:
                return waiting.id
        try:
            with transaction.atomic():
                return Job.objects.create(
                    id=new_id(), operation=spec.operation, input=dict(spec.input), container_id=spec.container,
                    run_at=spec.run_at, key=spec.key or None, max_attempts=spec.max_attempts,
                    every_seconds=int(spec.every.total_seconds()) if spec.every else None,
                    created_at=timezone.now()).id
        except IntegrityError:  # the same key was queued at the same moment
            return Job.objects.get(key=spec.key, status="queued").id

    def cancel(self, job_id: UUID) -> bool:
        from .models import Job

        return bool(Job.objects.filter(id=job_id, status="queued").update(status="cancelled"))

    def run_due(self, limit: int = 20, only: tuple[str, ...] = (), skip: tuple[str, ...] = ()) -> int:
        from functools import reduce
        from operator import or_

        from django.db import transaction
        from django.db.models import Q
        from django.utils import timezone

        from .models import Job

        now = timezone.now()
        Job.objects.filter(status="running", started_at__lt=now - STUCK_AFTER).update(status="queued", run_at=now)
        due = Job.objects.select_for_update(skip_locked=True).filter(status="queued", run_at__lte=now)
        if only:
            due = due.filter(reduce(or_, (Q(operation__startswith=o) for o in only)))
        if skip:
            due = due.exclude(reduce(or_, (Q(operation__startswith=o) for o in skip)))
        with transaction.atomic():
            claimed = list(due.order_by("run_at")[:limit])
            for job in claimed:
                job.status, job.started_at, job.attempts = "running", now, job.attempts + 1
                job.save(update_fields=["status", "started_at", "attempts"])
        for job in claimed:
            self._run(job)
        return len(claimed)

    def _run(self, job: Any) -> None:
        from .pipeline import Request, execute

        try:
            response = execute(Request(operation=job.operation, input=job.input, container=job.container_id,
                                       channel="job"), system=True)
        except Limited:
            self._retry(job, "limited")
        except KernelError as exc:
            self._stop(job, "dead", exc.code)
        except Exception as exc:
            self._retry(job, type(exc).__name__)
        else:
            job.result = response.data
            self._stop(job, "done", "")
            if job.every_seconds:
                self._repeat(job)

    def _retry(self, job: Any, error: str) -> None:
        from django.utils import timezone

        if job.attempts >= job.max_attempts:
            self._stop(job, "dead", error)
            return
        job.status, job.last_error = "queued", error[:200]
        job.run_at = timezone.now() + timedelta(seconds=RETRY_BASE_SECONDS * 2 ** (job.attempts - 1))
        job.save(update_fields=["status", "last_error", "run_at"])

    def _stop(self, job: Any, status: str, error: str) -> None:
        from django.utils import timezone

        job.status, job.last_error, job.finished_at = status, error[:200], timezone.now()
        job.save(update_fields=["status", "last_error", "finished_at", "result"])

    def _repeat(self, job: Any) -> None:
        from django.utils import timezone

        step = timedelta(seconds=job.every_seconds)
        nxt, now = job.run_at + step, timezone.now()
        while nxt <= now:
            nxt += step
        self.enqueue(JobSpec(operation=job.operation, input=job.input, container=job.container_id, run_at=nxt,
                             key=job.key or "", max_attempts=job.max_attempts, every=step))
