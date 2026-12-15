import io
from contextlib import ExitStack

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, TypeSpec, plugin, registry, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.documents.interface import api as documents
from siliconie.documents.interface.manage import READ, VOID
from siliconie.storage.interface.providers import Missing, Provider, Stored
from siliconie.storage.models import File

SHIPMENT = "logistics.shipment"


@plugin("memory")
class Memory(Provider):
    label = "Memory"

    def __init__(self):
        self.kept = {}

    def ready(self, ctx):
        return True

    def put(self, ctx, key, stream, content_type, max_bytes):
        self.kept[key] = stream.read()
        return Stored(len(self.kept[key]), "")

    def open(self, ctx, key):
        if key not in self.kept:
            raise Missing()
        return io.BytesIO(self.kept[key])

    def size(self, ctx, key):
        return len(self.kept[key]) if key in self.kept else None

    def delete(self, ctx, key):
        self.kept.pop(key, None)


class Layers(LayerTests):
    package = "siliconie.documents"


class Attacks(AttackTests):
    packages = ["documents"]


class Documents(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.memory = Memory()
        stack = ExitStack()
        stack.enter_context(registry.use("storage.provider", self.memory))
        self.addCleanup(stack.close)
        self.place = self.directory.add()
        self.token, self.boss = self.auth.issue()
        for p in (READ, VOID):
            self.grants.grant(self.boss, p, self.place)

    def op(self, operation, data=None, place=None):
        return self.call(operation, data, token=self.token, container=place or self.place).data

    def picture(self, place=None, purpose="documents.file", ready=True):
        f = File.objects.create(container_id=(place or self.place).id, name="door.jpg", content_type="image/jpeg",
                                size=3, provider="memory", key=f"k-{File.objects.count()}",
                                status="ready" if ready else "pending", purpose=purpose, created_at=timezone.now())
        self.memory.kept[f.key] = b"jpg"
        return str(f.id)

    def issue(self, kind=documents.PROOF_OF_DELIVERY, place=None, **given):
        with system_context((place or self.place).id) as ctx:
            return documents.issue(ctx, kind, **given)

    def test_documents_are_numbered_per_place_prefix_and_year(self):
        year = timezone.now().year
        first = self.issue(subject_type=SHIPMENT, subject_id="s1", data={"received_by": "Neema"})
        second = self.issue(subject_type=SHIPMENT, subject_id="s2")
        note = self.issue(documents.DELIVERY_NOTE, subject_type=SHIPMENT, subject_id="s1")
        elsewhere = self.issue(place=self.directory.add())
        self.assertEqual([first["number"], second["number"], note["number"], elsewhere["number"]],
                         [f"POD-{year}-000001", f"POD-{year}-000002", f"DN-{year}-000001", f"POD-{year}-000001"])
        about = self.op("documents.document.list", {"subject_type": SHIPMENT, "subject_id": "s1"})["items"]
        self.assertEqual([d["number"] for d in about], [first["number"], note["number"]])
        listed = self.op("documents.document.list", {"kind": documents.PROOF_OF_DELIVERY})["items"]
        self.assertEqual([d["number"] for d in listed], [second["number"], first["number"]])

    def test_files_must_be_the_places_uploads_for_documents(self):
        mine = self.picture()
        pending = self.picture(ready=False)  # its bytes have arrived: issuing makes it ready
        d = self.issue(files=[mine, pending])
        shown = self.op("documents.document.show", {"id": str(d["id"])})
        self.assertEqual(len(shown["links"]), 2)
        self.assertEqual(File.objects.get(id=pending).status, "ready")
        for wrong in (self.picture(purpose="form.answer"), self.picture(place=self.directory.add()), "nope"):
            with self.assertRaises(Invalid) as caught:
                self.issue(files=[wrong])
            self.assertEqual(caught.exception.fields, {"files": "document_file_unknown"})

    def test_a_document_is_voided_never_changed_and_kinds_are_types(self):
        d = self.issue()
        with self.assertRaises(Invalid):
            self.op("documents.document.void", {"id": str(d["id"]), "reason": ""})
        voided = self.op("documents.document.void", {"id": str(d["id"]), "reason": "Wrong shipment"})
        self.assertTrue(voided["void"])
        with self.assertRaises(Conflict):
            self.op("documents.document.void", {"id": str(d["id"]), "reason": "Again"})
        with self.assertRaises(NotFound):
            self.issue("documents.document")
        with types.use("test", TypeSpec("declaration", extends="documents.document", parent_version=1)):
            self.assertTrue(self.issue("declaration", prefix="CD")["number"].startswith("CD-"))
        with self.assertRaises(Invalid):
            self.issue(prefix="pod")

    def test_another_places_documents_cannot_be_reached(self):
        d = self.issue()
        elsewhere = self.directory.add()
        for p in (READ, VOID):
            self.grants.grant(self.boss, p, elsewhere)
        self.assertEqual(self.op("documents.document.list", place=elsewhere)["items"], [])
        for op, data in (("documents.document.show", {"id": str(d["id"])}),
                         ("documents.document.void", {"id": str(d["id"]), "reason": "x"})):
            with self.assertRaises(NotFound):
                self.op(op, data, place=elsewhere)
