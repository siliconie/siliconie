import io
import tempfile
from pathlib import Path

from django.test import override_settings

from siliconie.kernel import Upload
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.local_disk.domain.rules import BadKey, path_for
from siliconie.local_disk.infrastructure.disk import LocalDisk
from siliconie.storage.interface import api as storage
from siliconie.storage.interface.providers import Missing, NotSetUp, TooLarge
from support import ProviderTestCase


class Disk(ProviderTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root_dir = Path(folder.name) / "files"
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": self.root_dir})
        settings.enable()
        self.addCleanup(settings.disable)

    def test_files_are_kept_on_disk_through_storage(self):
        from siliconie.storage.infrastructure.bridge import Links

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                f, upload = storage.start(ctx, "notes.txt", "text/plain", 5, purpose="sample.notes")
        token = upload["url"].rsplit("/", 1)[-1]
        self.assertEqual(Links().receive(Upload("storage", token, io.BytesIO(b"hello"), 5, "text/plain")), 201)
        kept = list(self.root_dir.rglob("*"))
        self.assertEqual([p.read_bytes() for p in kept if p.is_file()], [b"hello"])
        with system_context(self.root.id) as ctx:
            link = storage.link(ctx, f["id"])
        found = Links().send("storage", link["url"].rsplit("/", 1)[-1])
        self.assertEqual((found.stream.read(), found.filename), (b"hello", "notes.txt"))
        found.stream.close()

    def test_it_keeps_all_or_nothing(self):
        disk = LocalDisk()
        with system_context(self.root.id) as ctx:
            self.assertTrue(disk.ready(ctx))
            with self.assertRaises(TooLarge):
                disk.put(ctx, "a/b", io.BytesIO(b"x" * 10), "text/plain", 9)
            self.assertEqual([p for p in self.root_dir.rglob("*") if p.is_file()], [])  # no part left behind
            stored = disk.put(ctx, "a/b", io.BytesIO(b"x" * 9), "text/plain", 9)
            self.assertEqual((stored.size, disk.size(ctx, "a/b")), (9, 9))
            disk.delete(ctx, "a/b")
            disk.delete(ctx, "a/b")  # nothing there is fine
            self.assertIsNone(disk.size(ctx, "a/b"))
            with self.assertRaises(Missing):
                disk.open(ctx, "a/b")

    def test_without_a_folder_it_is_not_set_up(self):
        with override_settings(SILICONIE_LOCAL_DISK={}), system_context(self.root.id) as ctx:
            self.assertFalse(LocalDisk().ready(ctx))
            with self.assertRaises(NotSetUp):
                LocalDisk().size(ctx, "a")

    def test_keys_cannot_leave_the_folder(self):
        root = Path(tempfile.gettempdir())
        self.assertEqual(path_for(root, "a/b-1"), (root / "a" / "b-1").resolve())
        for bad in ("../x", "a/../../x", "/etc/passwd", "a//b", "a\\b", "", "a/.b", "C:/x"):
            with self.assertRaises(BadKey):
                path_for(root, bad)


class Layers(LayerTests):
    package = "siliconie.local_disk"
