import hashlib
import io
from contextlib import ExitStack
from urllib.parse import urlsplit
from uuid import UUID

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, Upload, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.storage.application import files, routing, tokens
from siliconie.storage.infrastructure.bridge import Links
from siliconie.storage.interface import api as storage
from siliconie.storage.interface.providers import Direct, Missing, Provider, Stored, TooLarge
from siliconie.storage.models import File
from support import StorageTestCase

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 92


@plugin("memory")
class Memory(Provider):
    """Keeps bytes in a dict."""

    label = "Memory"

    def __init__(self, ready=True):
        self.kept, self.is_ready = {}, ready

    def ready(self, ctx):
        return self.is_ready

    def put(self, ctx, key, stream, content_type, max_bytes):
        body = stream.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise TooLarge()
        self.kept[key] = body
        return Stored(len(body), hashlib.sha256(body).hexdigest())

    def open(self, ctx, key):
        if key not in self.kept:
            raise Missing()
        return io.BytesIO(self.kept[key])

    def size(self, ctx, key):
        return len(self.kept[key]) if key in self.kept else None

    def delete(self, ctx, key):
        self.kept.pop(key, None)


@plugin("bucket")
class Bucket(Memory):
    """Hands out its own links, as an S3 bucket does."""

    label = "Bucket"
    direct = True

    def upload_link(self, ctx, key, content_type, size, expires):
        return Direct(f"https://bucket.example/{key}?put", headers={"Content-Type": content_type})

    def download_link(self, ctx, key, filename, content_type, inline, expires):
        return f"https://bucket.example/{key}?get&inline={int(inline)}"


def token_of(url):
    return urlsplit(url).path.rsplit("/", 1)[-1]


class Base(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.memory, self.bucket = Memory(), Bucket()
        self.use(self.memory, self.bucket)
        self.p, self.token = self.person("Asha")
        self.q, self.q_token = self.person("Juma")

    def use(self, *providers):
        stack = ExitStack()
        stack.enter_context(registry.use("storage.provider", *providers))
        self.addCleanup(stack.close)

    def choose(self, *names):
        self.as_system("kernel.settings.set", {"key": "storage.providers", "value": list(names)})

    def start(self, name="cake.png", size=len(PNG), content_type="image/png", token=None):
        return self.call("storage.file.upload", {"name": name, "size": size, "content_type": content_type},
                         token=token or self.token)

    def send(self, url, body, length=None):
        with self.captureOnCommitCallbacks(execute=True):
            status = Links().receive(Upload("storage", token_of(url), io.BytesIO(body),
                                            len(body) if length is None else length, "image/png"))
        self.settle()
        return status

    def fetch(self, url):
        found = Links().send("storage", token_of(url))
        return None if found is None else (found.stream.read(), found.inline, found.filename)


class Uploads(Base):
    def test_bytes_go_through_the_platform_to_the_first_provider(self):
        started = self.start()
        upload, f = started["upload"], started["file"]
        self.assertEqual((f["status"], f["name"], upload["method"], upload["direct"]),
                         ("pending", "cake.png", "PUT", False))
        self.assertTrue(upload["url"].startswith("/api/v1/files/storage/"))
        self.assertEqual(self.send(upload["url"], PNG), 201)
        self.assertEqual(self.send(upload["url"], PNG), 409)  # once only
        shown = self.call("storage.file.show", {"id": f["id"]}, token=self.token)
        self.assertEqual(shown["status"], "ready")
        row = File.objects.get(id=f["id"])
        self.assertEqual((row.provider, row.sha256), ("memory", hashlib.sha256(PNG).hexdigest()))
        self.assertNotIn("cake", row.key)  # keys never carry people's names for things
        self.assertEqual(self.memory.kept[row.key], PNG)

        link = self.call("storage.file.link", {"id": f["id"]}, token=self.token)
        self.assertEqual(self.fetch(link["url"]), (PNG, True, "cake.png"))  # a picture opens in the browser
        link = self.call("storage.file.link", {"id": f["id"], "download": True}, token=self.token)
        self.assertEqual(self.fetch(link["url"])[1], False)
        self.assertEqual([x["id"] for x in self.call("storage.file.list", {}, token=self.token)["items"]], [f["id"]])

    def test_bytes_the_platform_already_has_are_kept_at_once(self):
        with system_context(self.root.id) as ctx:
            kept = storage.keep(ctx, "tin.png", "image/png", PNG, purpose="test.moved", default=(1, ["image/*"]))
            self.assertEqual((kept["status"], kept["size"], kept["purpose"]), ("ready", len(PNG), "test.moved"))
            self.assertEqual(self.memory.kept[File.objects.get(id=kept["id"]).key], PNG)
            with self.assertRaises(Invalid):
                storage.keep(ctx, "tin.pdf", "application/pdf", b"%PDF", purpose="test.moved",
                             default=(1, ["image/*"]))

    def test_links_cannot_be_forged_reused_for_another_thing_or_kept(self):
        upload = self.start()["upload"]
        token = token_of(upload["url"])
        self.assertEqual(self.send(upload["url"][:-3] + "AAA", PNG), 403)
        self.assertIsNone(Links().send("storage", token))  # an upload link does not download
        data, _, signature = token.partition("~")
        parts = data.split(".")
        parts[3] = "1"  # expired in 1970
        self.assertEqual(self.send("/x/" + ".".join(parts) + "~" + signature, PNG), 403)
        with system_context(self.root.id):
            self.assertIsNone(tokens.read(token, tokens.PUT, 10**11))

    def test_the_bytes_must_be_the_size_given(self):
        upload = self.start()["upload"]
        self.assertEqual(self.send(upload["url"], PNG + b"more"), 413)
        self.assertEqual(self.send(upload["url"], PNG[:10]), 400)
        self.assertEqual(self.send(upload["url"], PNG + b"more", length=len(PNG)), 413)  # a client that lies
        self.assertEqual(self.memory.kept, {})
        self.assertEqual(self.send(upload["url"], PNG), 201)

    def test_names_types_and_sizes_are_checked(self):
        f = self.start(name="../../etc/Cake\x00 photo.png")["file"]
        self.assertEqual(f["name"], "Cake photo.png")
        for data, field in [({"name": "", "size": 5}, "name"), ({"name": "a", "size": 0}, "size"),
                            ({"name": "a", "size": 26 * 1024 * 1024}, "size"),
                            ({"name": "a", "size": 5, "content_type": "not a type"}, "content_type")]:
            with self.assertRaises(Invalid) as caught:
                self.call("storage.file.upload", data, token=self.token)
            self.assertEqual(list(caught.exception.fields), [field])
        self.as_system("kernel.settings.set", {"key": "storage.types", "value": ["image/*", "application/pdf"]})
        self.as_system("kernel.settings.set", {"key": "storage.max_size", "value": 1})
        self.start(name="a.pdf", content_type="application/pdf")
        with self.assertRaises(Invalid) as caught:
            self.start(name="a.exe", content_type="application/x-msdownload")
        self.assertEqual(caught.exception.fields, {"content_type": "type_not_allowed"})
        with self.assertRaises(Invalid) as caught:
            self.start(size=2 * 1024 * 1024)
        self.assertEqual(caught.exception.fields, {"size": "too_large"})

    def test_a_purpose_has_its_own_limits(self):
        voice = (15, ["audio/*"])
        mb = 1024 * 1024

        def start(purpose, kind, size, default=voice):
            with system_context(self.root.id) as ctx:
                return storage.start(ctx, "a", kind, size, purpose, default=default)

        with system_context(self.root.id) as ctx:
            self.assertEqual(storage.limits(ctx, "thread.voice", voice), {"max_bytes": 15 * mb, "types": ["audio/*"]})
            self.assertEqual(storage.limits(ctx, "thread.voice"), {"max_bytes": 25 * mb, "types": []})
        start("thread.voice", "audio/ogg", 14 * mb)
        for kind, size, field in [("audio/ogg", 16 * mb, "size"), ("video/mp4", 5, "content_type")]:
            with self.assertRaises(Invalid) as caught:
                start("thread.voice", kind, size)
            self.assertEqual(list(caught.exception.fields), [field])
        start("thread.video", "video/mp4", 90 * mb, default=(100, ["video/*"]))  # above the general 25
        self.as_system("kernel.settings.set", {"key": "storage.purposes",
                                               "value": {"thread": {"max_size": 5}, "thread.voice": {"types": []}}})
        with self.assertRaises(Invalid):
            start("thread.video", "video/mp4", 6 * mb, default=(100, ["video/*"]))  # the place's "thread" entry
        start("thread.voice", "video/mp4", 5)  # its own entry allows any type, and keeps the default size
        with system_context(self.root.id) as ctx:
            self.assertEqual(storage.limits(ctx, "thread.voice", voice), {"max_bytes": 15 * mb, "types": []})

    def test_a_direct_provider_takes_the_bytes_itself(self):
        self.choose("bucket", "memory")
        started = self.start()
        upload, f = started["upload"], started["file"]
        self.assertEqual((upload["direct"], upload["headers"]), (True, {"Content-Type": "image/png"}))
        self.assertTrue(upload["url"].startswith("https://bucket.example/"))
        with self.assertRaises(Invalid) as caught:
            self.call("storage.file.finish", {"id": f["id"]}, token=self.token)
        self.assertEqual(caught.exception.fields, {"file": "not_uploaded"})
        key = File.objects.get(id=f["id"]).key
        self.bucket.kept[key] = PNG[:5]
        with self.assertRaises(Invalid) as caught:
            self.call("storage.file.finish", {"id": f["id"]}, token=self.token)
        self.assertEqual(caught.exception.fields, {"file": "size_mismatch"})
        self.assertNotIn(key, self.bucket.kept)  # the wrong bytes are thrown away
        self.bucket.kept[key] = PNG
        self.assertEqual(self.call("storage.file.finish", {"id": f["id"]}, token=self.token)["status"], "ready")
        link = self.call("storage.file.link", {"id": f["id"]}, token=self.token)
        self.assertEqual(link["url"], f"https://bucket.example/{key}?get&inline=1")

    def test_new_files_go_to_the_first_provider_ready(self):
        self.memory.is_ready = False
        self.start()
        self.assertEqual(File.objects.get().provider, "bucket")
        self.bucket.is_ready = False
        with self.assertRaises(Conflict) as caught:
            self.start()
        self.assertEqual(caught.exception.code, "storage_not_set_up")
        self.memory.is_ready = True
        self.choose("other_store")  # not installed: nothing to use
        with self.assertRaises(Conflict):
            self.start()


class Owning(Base):
    def test_people_see_only_their_own_files_and_managers_see_all(self):
        boss, boss_token, org = self.owner("Boss")
        self.call("container.update", {"visibility": "public"}, token=boss_token, container=org["id"],
                  audience="manage")
        self.call("container.join", token=self.token, container=org["id"])
        f = self.call("storage.file.upload", {"name": "cake.png", "size": len(PNG)}, token=self.token,
                      container=org["id"])
        self.send(f["upload"]["url"], PNG)
        fid = f["file"]["id"]
        with self.assertRaises(NotFound):
            self.call("storage.file.show", {"id": fid}, token=boss_token, container=org["id"])
        with self.assertRaises(NotFound):  # nor from another place
            self.call("storage.file.show", {"id": fid}, token=self.token)
        listed = self.call("storage.place.list", {}, token=boss_token, container=org["id"], audience="manage")
        self.assertEqual([(x["id"], x["provider"]) for x in listed["items"]], [(fid, "memory")])
        self.assertTrue(self.call("storage.place.link", {"id": fid}, token=boss_token, container=org["id"],
                                  audience="manage")["url"])
        with self.assertRaises(Forbidden):
            self.call("storage.place.list", {}, token=self.token, container=org["id"], audience="manage")
        self.call("storage.place.delete", {"id": fid}, token=boss_token, container=org["id"], audience="manage")
        self.assertFalse(File.objects.filter(id=fid).exists())  # the purge job ran
        self.assertEqual(self.memory.kept, {})

    def test_a_copy_for_another_place_is_a_file_of_its_own(self):
        boss, boss_token, org = self.owner("Boss")
        made = self.start()
        fid = UUID(made["file"]["id"])
        here, there = self.ctx(self.p, self.root), self.ctx(boss, org["id"])
        with self.assertRaises(Invalid):  # its bytes are not here yet
            storage.copy(here, fid, there, purpose="test.copy")
        self.send(made["upload"]["url"], PNG)
        with self.assertRaises(NotFound):  # not one of that place
            storage.copy(there, fid, here, purpose="test.copy")
        copy = storage.copy(here, fid, there, purpose="test.copy", person=boss.id)
        self.assertEqual((copy["name"], copy["container"], copy["status"], copy["purpose"], copy["created_by"]),
                         ("cake.png", UUID(org["id"]), "ready", "test.copy", boss.id))
        self.assertEqual(File.objects.get(id=copy["id"]).sha256, hashlib.sha256(PNG).hexdigest())
        self.call("storage.file.delete", {"id": str(fid)}, token=self.token)
        self.assertEqual(list(self.memory.kept.values()), [PNG])
        self.call("kernel.settings.set", {"key": "storage.purposes", "value": {"test.copy": {"types": ["text/*"]}}},
                  token=boss_token, container=org["id"], audience="manage")
        with self.assertRaises(Invalid):  # the other place's limits
            storage.copy(there, copy["id"], self.ctx(boss, org["id"]), purpose="test.copy")

    def test_a_place_standing_on_its_own_gets_the_platforms_full_file_address(self):
        """storage.link_root is a platform setting: a place that is its own root (not under the platform) reads it
        from the platform too, so its files' links carry the API's full address and open from another site."""
        boss, boss_token, org = self.owner("Boss")
        self.as_system("kernel.settings.set", {"key": "storage.link_root", "value": "https://api.example/api/v1/files"})
        with system_context(UUID(org["id"])) as ctx:
            standing_alone = self.root.id not in ctx.container.path
            kept = storage.keep(ctx, "id.png", "image/png", PNG, purpose="test.moved", default=(1, ["image/*"]))
            url = storage.link(ctx, kept["id"])["url"]
        self.assertTrue(standing_alone)
        self.assertTrue(url.startswith("https://api.example/api/v1/files/storage/"), url)
        self.assertEqual(self.fetch(url)[0], PNG)

    def test_deleting_removes_the_bytes_and_unfinished_uploads_are_forgotten(self):
        done = self.start()
        self.send(done["upload"]["url"], PNG)
        left = self.start(name="half.png")["file"]
        self.call("storage.file.delete", {"id": done["file"]["id"]}, token=self.token)
        self.assertEqual(self.memory.kept, {})
        with self.assertRaises(NotFound):
            self.call("storage.file.show", {"id": done["file"]["id"]}, token=self.token)
        with system_context(self.root.id) as ctx:
            self.assertTrue(files.forget(ctx, left["id"]))
        self.assertFalse(File.objects.exists())

    def test_other_packages_keep_files_for_their_records(self):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                f, upload = storage.start(ctx, "receipt.pdf", "application/pdf", 4, purpose="form.answer",
                                          person=self.p.id)
        self.assertEqual(self.send(upload["url"], b"%PDF"), 201)
        with system_context(self.root.id) as ctx:
            self.assertEqual(storage.file(ctx, f["id"])["purpose"], "form.answer")
            self.assertEqual(self.fetch(storage.link(ctx, f["id"])["url"])[:2], (b"%PDF", True))
            with self.assertRaises(Invalid):
                storage.start(ctx, "x", "", 1, purpose="Not A Purpose")
        # a person's account closing deletes their own uploads, and keeps files a place keeps for its records
        mine = self.start()
        self.send(mine["upload"]["url"], PNG)
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                from siliconie.storage.application import personal

                self.assertEqual(len(personal.export(ctx, self.p.id)["files"]), 2)
                personal.erase(ctx, self.p.id)
        self.settle()
        self.assertEqual(list(File.objects.values_list("purpose", "created_by")), [("form.answer", None)])


class Providers(Base):
    def test_staff_see_the_providers_and_test_one(self):
        self.memory.is_ready = False
        with system_context(self.root.id) as ctx:
            out = routing.overview(ctx)
            self.assertEqual([(x["name"], x["ready"], x["direct"], x["position"]) for x in out["items"]],
                             [("memory", False, False, 1), ("bucket", True, True, 2)])
            self.assertEqual(routing.test(ctx, "bucket"), {"provider": "bucket", "direct": True, "size": 23})
            self.assertEqual(self.bucket.kept, {})  # the test bytes are gone
            with self.assertRaises(Invalid) as caught:
                routing.test(ctx, "memory")
            self.assertEqual(caught.exception.fields, {"provider": "not_set_up"})
            with self.assertRaises(NotFound):
                routing.test(ctx, "nobody")


class Layers(LayerTests):
    package = "siliconie.storage"
