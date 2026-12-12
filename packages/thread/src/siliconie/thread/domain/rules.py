"""Thread's rules, given facts already fetched: decide, never fetch."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    out = value.strip() if isinstance(value, str) else ""
    if required and not out:
        raise Rejected(field, "required")
    if len(out) > limit:
        raise Rejected(field, "too_long")
    return out


def direct_key(a: UUID, b: UUID) -> str:
    return ":".join(sorted([str(a), str(b)]))


def find(participants: list[e.Participant], person: UUID) -> e.Participant | None:
    return next((p for p in participants if p.person_id == person and p.active), None)


def admins(participants: list[e.Participant], *, excluding: UUID | None = None) -> int:
    return sum(1 for p in participants if p.active and p.role == e.ADMIN and p.person_id != excluding)


def can_manage(thread: e.Thread, me: e.Participant | None) -> bool:
    """Change a group's title, members and roles: its admins."""
    return thread.kind == e.GROUP and me is not None and me.active and me.role == e.ADMIN


def can_moderate(thread: e.Thread, me: e.Participant | None, subject_moderator: bool = False) -> bool:
    """Pin messages and delete others' messages: a group's admins and moderators, both people of a direct thread
    (pinning only), and a subject's moderators as its package says."""
    if thread.kind == e.SUBJECT:
        return subject_moderator
    if me is None or not me.active:
        return False
    return thread.kind == e.DIRECT or me.role in (e.ADMIN, e.MODERATOR)


def may_post(thread: e.Thread, me: e.Participant) -> None:
    if thread.status != e.ACTIVE:
        raise Refused("thread_archived")
    if thread.broadcast and me.role != e.ADMIN:
        raise Refused("broadcast_only")


def attachment_kind(content_type: str, asked: Any) -> str:
    """What an attachment is: as the app says (a voice note is ``voice``, a recorded sound), or from its type."""
    major = content_type.split("/", 1)[0]
    if asked:
        if asked not in e.ATTACHMENT_KINDS:
            raise Rejected("attachments", "invalid")
        if asked == e.IMAGE and major != "image" or asked in (e.VIDEO,) and major != "video" \
                or asked == e.VOICE and major not in ("audio", "video"):
            raise Rejected("attachments", "wrong_kind")
        return str(asked)
    return {"image": e.IMAGE, "video": e.VIDEO, "audio": e.VOICE}.get(major, e.DOCUMENT)


# What each kind of attachment may be unless the place sets its own (storage.purposes): megabytes, types.
LIMITS = {e.IMAGE: (15, ["image/*"]), e.VIDEO: (100, ["video/*"]), e.VOICE: (15, ["audio/*", "video/webm"]),
          e.DOCUMENT: (25, [])}


def purpose_of(kind: str) -> str:
    """The storage purpose an attachment is kept for, one for each kind so each has its own limits."""
    return f"thread.{kind}"


def kept_for(purpose: str) -> str | None:
    """The kind an upload was made for, from its purpose (None: not a thread attachment). Uploads from before
    kinds had their own purposes are ``thread.attachment``, any kind."""
    if purpose == "thread.attachment":
        return ""
    kind = purpose.removeprefix("thread.") if purpose.startswith("thread.") else ""
    return kind if kind in e.ATTACHMENT_KINDS else None


def media(kind: str, duration_ms: Any, width: Any, height: Any, waveform: Any) -> tuple:
    """The details an app gives about a picture, video or voice note, checked."""

    def whole(v: Any, top: int) -> int | None:
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= top:
            raise Rejected("attachments", "invalid")
        return v

    duration = whole(duration_ms, 24 * 3600 * 1000)
    w, h = whole(width, 20000), whole(height, 20000)
    wave = list(waveform or [])
    if len(wave) > e.WAVEFORM_MAX or any(whole(x, 100) is None for x in wave):
        raise Rejected("attachments", "invalid")
    if kind == e.VOICE and duration is None:
        raise Rejected("attachments", "duration_required")
    if kind not in (e.VOICE,):
        wave = []
    if kind not in (e.VOICE, e.VIDEO):
        duration = None
    if kind not in (e.IMAGE, e.VIDEO):
        w = h = None
    return duration, w, h, wave


def message_content(body: Any, attachments: int, sticker: bool) -> str:
    """A person's message says something, carries attachments, or is a sticker alone."""
    said = text(body, "body", e.BODY_MAX)
    if attachments > e.ATTACHMENTS_MAX:
        raise Rejected("attachments", "too_many")
    if sticker and (said or attachments):
        raise Rejected("sticker", "alone")
    if not (said or attachments or sticker):
        raise Rejected("body", "required")
    return said


def may_edit(message: e.Message, person: UUID) -> None:
    if message.sender_id != person or message.kind not in (e.TEXT,):
        raise Refused("not_your_message")
    if message.deleted:
        raise Refused("message_deleted")
    if message.forwarded_from is not None:
        raise Refused("forwarded_unchanged")


def preview(message: e.Message) -> str:
    if message.deleted:
        return ""
    body = message.body.replace("\n", " ")
    return body if len(body) <= e.PREVIEW else body[: e.PREVIEW - 1].rstrip() + "…"
