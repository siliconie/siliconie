"""A small package used by the kernel's tests."""
from dataclasses import dataclass
from uuid import UUID

from typing import Any, ClassVar

from siliconie.kernel import (CONTAINER, Audience, Role, Template, PLATFORM, Bool, Choice, Conflict, Context, Contract,
                              Duration, Invalid, Limit, Manifest, Mode, Number, Page, PersonalData, ResourceRef, Settings, Text,
                              TypeSpec, can, command, contract, event, on, paginate, plugin, query, visible)

from .models import Note, Seen


@event("sample.note.created")
class NoteCreated:
    note: UUID
    title: str


@event("sample.note.pinned", extends="sample.note.created")
class NotePinned(NoteCreated):
    """A kind of note created: listeners of sample.note.created hear it too."""

    pinned_by: UUID


# Types: shape (abstract) > polygon (abstract) > square, and shape > circle. Shapes supply sample.shape_kind;
# polygon's plug-in serves square too, as a method is inherited. Every shape is drawable.

@contract
class ShapeKind(Contract):
    name = "sample.shape_kind"
    mode = Mode.ALL
    type: ClassVar[str] = ""

    def corners(self) -> int:
        raise NotImplementedError


@plugin("polygon")
class PolygonKind(ShapeKind):
    type = "sample.polygon"

    def corners(self) -> int:
        return 4


@plugin("circle")
class CircleKind(ShapeKind):
    type = "sample.circle"

    def corners(self) -> int:
        return 0


@contract
class Drawable(Contract):
    name = "sample.drawable"
    mode = Mode.ALL
    type: ClassVar[str] = ""


@plugin("shape")
class DrawShape(Drawable):
    type = "sample.shape"


@dataclass
class NewNote:
    title: str
    fail: bool = False
    pinned: bool = False


@dataclass
class NoteId:
    id: UUID


@command("sample.note.create", permission="sample.note.create", resource="sample.note", audiences=["member"])
def create_note(ctx: Context, data: NewNote) -> dict:
    note = Note.objects.create(title=data.title, created_by=ctx.actor.id)
    ctx.changed("title", resource=note.id)
    if data.pinned:
        ctx.emit(NotePinned(note=note.id, title=note.title, pinned_by=ctx.actor.id))
    else:
        ctx.emit(NoteCreated(note=note.id, title=note.title))
    if data.fail:
        raise Conflict(code="sample_failure")
    return {"id": note.id, "title": note.title}


@command("sample.note.delete", permission="sample.note.delete", resource="sample.note",
         audiences=["member", "manage"])
def delete_note(ctx: Context, data: NoteId) -> None:
    Note.objects.get(id=data.id).delete()


@command("sample.note.archive", permission="sample.note.archive", resource="sample.note", audiences=["member"])
def archive_note(ctx: Context, data: NoteId) -> dict:
    """Falls under sample.note.delete: whoever may delete a note may archive it."""
    return {"archived": Note.objects.filter(id=data.id).exists()}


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


def _no_night(ctx: Context, value: Any) -> None:
    if value == "night":
        raise Invalid(fields={"value": "not_yet"})


settings = Settings("sample", [
    Text("greeting", default="hello"),
    Number("max_notes", default=10, minimum=1, maximum=100, scope=CONTAINER),
    Bool("maintenance", default=False, scope=PLATFORM),
    Duration("session", default="1d", maximum="30d"),
    Choice("theme", default="light", choices=["light", "dark", "night"], personal=True, check=_no_night),
])

manifest = Manifest(
    name="sample",
    version="0.0.1",
    requires={"kernel": ">=0.1"},
    commands=[create_note, delete_note, archive_note, list_notes, ping, boom],
    events=[NoteCreated, NotePinned],
    listeners=[remember],
    permissions=["sample.note.create", "sample.note.delete", "sample.note.archive", "sample.note.read",
                 "sample.ping", "sample.boom"],
    permission_parents={"sample.note.archive": "sample.note.delete"},
    contracts=[ShapeKind, Drawable],
    plugins=[PolygonKind, CircleKind, DrawShape],
    types=[TypeSpec("sample.shape", abstract=True, hooks="sample.shape_kind", summary="Something with an outline"),
           TypeSpec("sample.polygon", extends="sample.shape", abstract=True),
           TypeSpec("sample.square", extends="sample.polygon", parent_version=1),
           TypeSpec("sample.circle", extends="sample.shape"),
           # Actors: the kernel accepts only the kinds installed packages declare below ``actor``. A platform
           # gets them from the actor package; the kernel's own tests declare the least they need here.
           TypeSpec("actor", abstract=True, summary="Anyone or anything that acts"),
           TypeSpec("person", extends="actor", summary="A human")],
    implements={"sample.shape": ["sample.drawable"]},
    settings=settings,
    audiences=[Audience("partner", "Partners", description="Outside organisations a container works with.")],
    roles=[Role("member", "member", ["sample.note.create", "sample.note.read"]),
           Role("owner", "manage", ["sample.note.delete"]),
           Role("viewer", "partner", ["sample.note.read"], label="Viewer")],
    personal_data=[PersonalData("sample.notes", export_notes, erase_notes, "Notes a person wrote")],
    templates=[Template("sample.welcome", subject="Welcome, {{ name }}", body="Your code is {{ code }}.",
                        translations={"sw": ("Karibu, {{ name }}", "Nambari yako ni {{ code }}.")})],
)
