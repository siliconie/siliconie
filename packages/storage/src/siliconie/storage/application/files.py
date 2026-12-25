"""Keeping files: start an upload, take its bytes (or check the provider has them), hand out links to them,
and delete them.

An upload has two steps. ``start`` records the file as pending and answers where to send its bytes: the
provider's own link for a ``direct`` provider, otherwise a signed link to this platform (``/files/storage/…``),
which streams them on to the provider. Once the bytes are there the file is ready; a ``direct`` upload is
``finish``ed by the client. A pending file nobody finishes is forgotten after a day.
"""
from __future__ import annotations

import io

import logging
from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Download, Invalid, NotFound, Upload, jobs, new_id
from siliconie.kernel.isolation import system_context

from ..domain import rules
from ..domain.entities import DELETED, PENDING, READY, File
from . import routing, tokens
from .events import FileDeleted, FileStored
from .ports import Missing, NotSetUp, TooLarge, now, providers, refusals, store

log = logging.getLogger("siliconie.storage")

MAX_SIZE = "storage.max_size"
TYPES = "storage.types"
PURPOSES = "storage.purposes"
LINKS = "storage.link_root"
UPLOAD_FOR = 3600  # seconds an upload link works
LINK_FOR = 900  # seconds a download link works
FORGET_AFTER = timedelta(days=1)
PURGE, FORGET = "storage.file.purge", "storage.file.forget"
MB = 1024 * 1024


def limit(ctx: Context) -> int:
    return int(ctx.settings(MAX_SIZE) or 25) * MB


def allowed_types(ctx: Context) -> list[str]:
    value = ctx.settings(TYPES)
    return [str(v) for v in value] if isinstance(value, list) else []


def limits(ctx: Context, purpose: str, default: tuple[float, list[str]] | None = None) -> tuple[int, list[str]]:
    """The largest size (bytes) and the types kept for a purpose here. The place's own entry for the purpose in
    ``storage.purposes`` comes first, then the default the purpose's package gives, then the place's general
    ``max_size`` and ``types``."""
    size_mb, types = rules.purpose_limits(ctx.settings(PURPOSES), purpose)
    if default is not None:
        size_mb = size_mb if size_mb is not None else default[0]
        types = types if types is not None else list(default[1])
    return (int(size_mb * MB) if size_mb is not None else limit(ctx),
            types if types is not None else allowed_types(ctx))


def link_root(ctx: Context) -> str:
    return str(ctx.settings(LINKS) or "/api/v1/files").rstrip("/")


def start(ctx: Context, name: str, content_type: str, size: int, *, purpose: str = "",
          person: UUID | None = None, default: tuple[float, list[str]] | None = None) -> tuple[File, dict[str, Any]]:
    """Record a new file, pending, and answer where to send its bytes. ``default`` is the purpose's own limits
    (megabytes, types) when the place sets none for it."""
    with refusals():
        name = rules.clean_name(name)
        content_type = rules.clean_type(content_type)
        purpose = rules.check_purpose(purpose)
        largest, types = limits(ctx, purpose, default)
        rules.check_size(int(size), largest)
        rules.check_type(content_type, types)
    try:
        provider_name, provider = routing.writer(ctx)
    except Exception:
        raise Conflict(code="storage_not_set_up") from None
    at, file_id = now(), new_id()
    f = File(id=file_id, container_id=ctx.container.id, name=name, content_type=content_type, size=int(size),
             provider=provider_name, key=rules.key_for(ctx.container.id, file_id, at), purpose=purpose,
             created_by=person, created_at=at)
    store().files.add(f)
    jobs.schedule(FORGET, {"id": str(f.id)}, container=ctx.container.id, at=at + FORGET_AFTER,
                  key=f"storage:forget:{f.id}", max_attempts=3)
    expires = at + timedelta(seconds=UPLOAD_FOR)
    direct = provider.upload_link(ctx, f.key, content_type, f.size, UPLOAD_FOR) if provider.direct else None
    if direct is not None:
        target = {"url": direct.url, "method": direct.method, "headers": dict(direct.headers), "direct": True}
    else:
        token = tokens.make(tokens.PUT, f.id, f.container_id, int(expires.timestamp()))
        target = {"url": f"{link_root(ctx)}/storage/{token}", "method": "PUT",
                  "headers": {"Content-Type": content_type}, "direct": False}
    return f, {**target, "expires_at": expires}


def get(ctx: Context, file_id: UUID, *, deleted: bool = False) -> File:
    """A file of this place. Raises NotFound for another place's file."""
    f = store().files.get(file_id)
    if f is None or f.container_id != ctx.container.id or (f.status == DELETED and not deleted):
        raise NotFound(code="file_not_found")
    return f


def _stored(ctx: Context, f: File, sha256: str) -> File:
    f.status, f.sha256, f.stored_at = READY, sha256, now()
    store().files.save(f)
    ctx.emit(FileStored(file=f.id, container=f.container_id, purpose=f.purpose, size=f.size))
    return f


def receive(upload: Upload) -> int:
    """The bytes of an upload, sent to its signed link. Answers an HTTP status."""
    claim = tokens.read(upload.token, tokens.PUT, now().timestamp())
    if claim is None:
        return 403
    if upload.length is not None and upload.length < 1:
        return 400
    with system_context(claim.container) as ctx:
        f = store().files.get(claim.file)
        if f is None or f.container_id != claim.container:
            return 404
        if f.status != PENDING:
            return 409
        if upload.length is not None and upload.length > f.size:
            return 413
        provider = providers().get(f.provider)
        if provider is None:
            return 503
        try:
            stored = provider.put(ctx, f.key, upload.stream, f.content_type, f.size)
        except TooLarge:
            return 413
        except NotSetUp:
            return 503
        if stored.size != f.size:
            provider.delete(ctx, f.key)
            return 400
        _stored(ctx, f, stored.sha256)
    return 201


def finish(ctx: Context, file_id: UUID) -> File:
    """Check the provider has a ``direct`` upload's bytes, and make the file ready."""
    f = get(ctx, file_id)
    if f.status == READY:
        return f
    provider = providers().get(f.provider)
    if provider is None:
        raise Conflict(code="storage_not_set_up")
    found = provider.size(ctx, f.key)
    if found is None:
        raise Invalid(fields={"file": "not_uploaded"})
    if found != f.size:
        provider.delete(ctx, f.key)
        raise Invalid(fields={"file": "size_mismatch"})
    return _stored(ctx, f, "")


def copy(ctx: Context, f: File, there: Context, *, purpose: str = "", person: UUID | None = None) -> File:
    """The same bytes as a new file of another place, kept by that place's provider and within its limits. ``ctx`` is
    in the place the file belongs to."""
    if not f.ready:
        raise Invalid(fields={"file": "not_ready"})
    with refusals():
        purpose = rules.check_purpose(purpose)
        largest, types = limits(there, purpose)
        rules.check_size(f.size, largest)
        rules.check_type(f.content_type, types)
    source = providers().get(f.provider)
    try:
        provider_name, provider = routing.writer(there)
        if source is None:
            raise NotSetUp()
        stream = source.open(ctx, f.key)
    except Missing:
        raise NotFound(code="file_not_found") from None
    except Exception:
        raise Conflict(code="storage_not_set_up") from None
    at, file_id = now(), new_id()
    made = File(id=file_id, container_id=there.container.id, name=f.name, content_type=f.content_type, size=f.size,
                provider=provider_name, key=rules.key_for(there.container.id, file_id, at), purpose=purpose,
                created_by=person, created_at=at)
    try:
        stored = provider.put(there, made.key, stream, made.content_type, made.size)
    finally:
        stream.close()
    if stored.size != f.size:
        provider.delete(there, made.key)
        raise Conflict(code="storage_not_set_up")
    store().files.add(made)
    return _stored(there, made, stored.sha256)


def keep(ctx: Context, name: str, content_type: str, data: bytes, *, purpose: str = "", person: UUID | None = None,
         default: tuple[float, list[str]] | None = None) -> File:
    """Bytes the platform already has (a file moved from another system, say) kept as a ready file of this place,
    within the purpose's limits."""
    with refusals():
        name = rules.clean_name(name)
        content_type = rules.clean_type(content_type)
        purpose = rules.check_purpose(purpose)
        largest, types = limits(ctx, purpose, default)
        rules.check_size(len(data), largest)
        rules.check_type(content_type, types)
    try:
        provider_name, provider = routing.writer(ctx)
    except Exception:
        raise Conflict(code="storage_not_set_up") from None
    at, file_id = now(), new_id()
    f = File(id=file_id, container_id=ctx.container.id, name=name, content_type=content_type, size=len(data),
             provider=provider_name, key=rules.key_for(ctx.container.id, file_id, at), purpose=purpose,
             created_by=person, created_at=at)
    stored = provider.put(ctx, f.key, io.BytesIO(data), content_type, len(data))
    if stored.size != len(data):
        provider.delete(ctx, f.key)
        raise Conflict(code="storage_not_set_up")
    store().files.add(f)
    return _stored(ctx, f, stored.sha256)


def link(ctx: Context, f: File, *, download: bool = False) -> dict[str, Any]:
    """A short-lived link to a ready file's bytes. Safe types open in the browser unless ``download``."""
    if not f.ready:
        raise Invalid(fields={"file": "not_ready"})
    provider = providers().get(f.provider)
    if provider is None:
        raise Conflict(code="storage_not_set_up")
    inline = rules.inline(f.content_type) and not download
    expires = now() + timedelta(seconds=LINK_FOR)
    url = provider.download_link(ctx, f.key, f.name, f.content_type, inline, LINK_FOR) if provider.direct else None
    if url is None:
        token = tokens.make(tokens.GET, f.id, f.container_id, int(expires.timestamp()), inline)
        url = f"{link_root(ctx)}/storage/{token}"
    return {"url": url, "expires_at": expires}


def send(token: str) -> Download | None:
    """The bytes a signed download link points at."""
    claim = tokens.read(token, tokens.GET, now().timestamp())
    if claim is None:
        return None
    with system_context(claim.container) as ctx:
        f = store().files.get(claim.file)
        if f is None or f.container_id != claim.container or not f.ready:
            return None
        provider = providers().get(f.provider)
        if provider is None:
            return None
        try:
            stream = provider.open(ctx, f.key)
        except (Missing, NotSetUp):
            return None
    return Download(stream, f.content_type, f.size, f.name, inline=claim.inline)


def delete(ctx: Context, f: File) -> File:
    """Delete a file now; its bytes are removed by a job right after."""
    if f.status == DELETED:
        return f
    f.status, f.deleted_at = DELETED, now()
    store().files.save(f)
    jobs.schedule(PURGE, {"id": str(f.id)}, container=f.container_id, key=f"storage:purge:{f.id}")
    ctx.emit(FileDeleted(file=f.id, container=f.container_id, purpose=f.purpose))
    return f


def purge(ctx: Context, file_id: UUID) -> bool:
    """Remove a deleted file's bytes, then its record."""
    f = store().files.get(file_id)
    if f is None or f.status != DELETED:
        return False
    provider = providers().get(f.provider)
    if provider is not None:
        provider.delete(ctx, f.key)  # a failure raises, and the job tries again
    store().files.remove(f.id)
    return True


def forget(ctx: Context, file_id: UUID) -> bool:
    """Remove an upload nobody finished: whatever bytes came, and its record."""
    f = store().files.get(file_id)
    if f is None or f.status != PENDING:
        return False
    provider = providers().get(f.provider)
    if provider is not None:
        try:
            provider.delete(ctx, f.key)
        except Exception:
            log.warning("the storage provider %s kept the bytes of an unfinished upload", f.provider)
    store().files.remove(f.id)
    return True


def page(ctx: Context, before: str | None, limit_: int, *, created_by: UUID | None = None,
         purpose: str | None = None) -> list[File]:
    return store().files.page(ctx.container.id, before, limit_, created_by=created_by, purpose=purpose)


def read(ctx: Context, f: File, most: int) -> bytes:
    """A ready file's bytes, for a package that works on them on the server (reading a scan). At most ``most``
    bytes: a larger file is refused rather than cut."""
    if not f.ready:
        raise Invalid(fields={"file": "not_ready"})
    if f.size > most:
        raise Invalid(fields={"file": "too_large"})
    source = providers().get(f.provider)
    try:
        if source is None:
            raise NotSetUp()
        stream = source.open(ctx, f.key)
    except Missing:
        raise NotFound(code="file_not_found") from None
    except Exception:
        raise Conflict(code="storage_not_set_up") from None
    try:
        data = stream.read(most + 1)
    finally:
        stream.close()
    if len(data) > most:
        raise Invalid(fields={"file": "too_large"})
    return data
