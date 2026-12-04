"""A small package used by the kernel's tests."""
from dataclasses import dataclass
from uuid import UUID

from siliconie.kernel import (CONTAINER, Audience, Role, Template, PLATFORM, Bool, Conflict, Context, Duration, Limit, Manifest, Number,
                              Page, PersonalData, ResourceRef, Settings, Text, can, command, event, on, paginate, query, visible)

from .models import Note, Seen


@event("sample.note.created")
class NoteCreated:
    note: UUID
    title: str


@dataclass
class NewNote:
    title: str
    fail: bool = False


@dataclass
class NoteId:
    id: UUID


@command("sample.note.create", permission="sample.note.create", resource="sample.note", audiences=["member"])
def create_note(ctx: Context, data: NewNote) -> dict:
    note = Note.objects.create(title=data.title, created_by=ctx.actor.id)
    ctx.changed("title", resource=note.id)
    ctx.emit(NoteCreated(note=note.id, title=note.title))
    if data.fail:
        raise Conflict(code="sample_failure")
    return {"id": note.id, "title": note.title}


@command("sample.note.delete", permission="sample.note.delete", resource="sample.note",
         audiences=["member", "manage"])
def delete_note(ctx: Context, data: NoteId) -> None:
    Note.objects.get(id=data.id).delete()


@command("sample.boom", permission="sample.boom")
def boom(ctx: Context) -> None:
    raise RuntimeError("the sample package fails on purpose")


@dataclass
class ListNotes(Page):
    pass


@query("sample.note.list", permission="sample.note.read", audiences=["member", "partner"])
def list_notes(ctx: Context, data: ListNotes) -> dict:
    rows = visible(ctx, "sample.note.read", Note.objects.all())
    return paginate(ctx, rows, data, lambda n: {
        "id": n.id, "title": n.title,
        "can": can(ctx, {"delete": "sample.note.delete"}, ResourceRef("sample.note", n.id)),
    })


@query("sample.ping", permission="sample.ping", anonymous=True, limits=(Limit(3, 60, per="address"),))
def ping(ctx: Context) -> dict:
    return {"pong": True, "actor": ctx.actor.kind, "audience": ctx.audience, "address": ctx.address,
            "user_agent": ctx.user_agent}


def export_notes(ctx: Context, person: UUID) -> list:
    return [{"id": n.id, "title": n.title, "deleted": n.deleted_at is not None}
            for n in Note.with_deleted.filter(created_by=person).order_by("id")]


def erase_notes(ctx: Context, person: UUID) -> int:
    n, _counts = Note.with_deleted.filter(created_by=person).delete()
    return n


@on("sample.note.created")
def remember(ctx: Context, e: NoteCreated) -> None:
    Seen.objects.get_or_create(event=str(e.note), title=e.title)


settings = Settings("sample", [
    Text("greeting", default="hello"),
    Number("max_notes", default=10, minimum=1, maximum=100, scope=CONTAINER),
    Bool("maintenance", default=False, scope=PLATFORM),
    Duration("session", default="1d", maximum="30d"),
])

manifest = Manifest(
    name="sample",
    version="0.0.1",
    requires={"kernel": ">=0.1"},
    commands=[create_note, delete_note, list_notes, ping, boom],
    events=[NoteCreated],
    listeners=[remember],
    permissions=["sample.note.create", "sample.note.delete", "sample.note.read", "sample.ping", "sample.boom"],
    settings=settings,
    audiences=[Audience("partner", "Partners", description="Outside organisations a container works with.")],
    roles=[Role("member", "member", ["sample.note.create", "sample.note.read"]),
           Role("owner", "manage", ["sample.note.delete"]),
           Role("viewer", "partner", ["sample.note.read"], label="Viewer")],
    personal_data=[PersonalData("sample.notes", export_notes, erase_notes, "Notes a person wrote")],
    templates=[Template("sample.welcome", subject="Welcome, {{ name }}", body="Your code is {{ code }}.",
                        translations={"sw": ("Karibu, {{ name }}", "Nambari yako ni {{ code }}.")})],
)
