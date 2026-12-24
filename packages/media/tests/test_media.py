import io
import tempfile
from pathlib import Path

from django.test import override_settings

from siliconie.kernel import Conflict, Invalid, NotFound, Upload
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.media.interface import api as media
from siliconie.storage.infrastructure.bridge import Links
from siliconie.storage.interface import api as storage

from support import MediaTestCase


class Layers(LayerTests):
    package = "siliconie.media"


class Attacks(AttackTests):
    packages = ["media"]


class LibraryTests(MediaTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)
        self.boss, self.shop = self.owner("Boss")

    def manage(self, op, data=None, who=None, place=None):
        return self.call(f"media.{op}", data, who or self.boss, place or self.shop)

    def uploaded(self, name="roof.png", content_type="image/png", place=None, who=None, **extra):
        started = self.manage("asset.upload", {"name": name, "content_type": content_type, "size": 4}, who, place)
        token = started["upload"]["url"].rsplit("/", 1)[-1]
        Links().receive(Upload("storage", token, io.BytesIO(b"\x89PNG"), 4, content_type))
        with system_context(self.id_of(place or self.shop)) as ctx:
            storage.finish(ctx, started["file"]["id"])
        return self.manage("asset.add", {"file": started["file"]["id"], **extra}, who, place)

    def test_files_go_into_folders_with_words_for_those_who_cant_see_them(self):
        photos = self.manage("folder.create", {"name": "Photos"})
        church = self.manage("folder.create", {"name": "Church", "parent": photos["id"]})
        with self.assertRaises(Invalid) as same:
            self.manage("folder.create", {"name": "photos"})
        self.assertEqual(same.exception.fields, {"name": "folder_exists"})
        roof = self.uploaded(alt="The new iron roof", folder=church["id"], tags=["Roof", "2026"])
        self.assertEqual((roof["kind"], roof["alt"], roof["tags"], roof["folder"]),
                         ("image", "The new iron roof", ["roof", "2026"], church["id"]))
        self.assertTrue(roof["url"])
        self.uploaded("minutes.pdf", "application/pdf")
        self.assertEqual([a["name"] for a in self.manage("asset.list", {"kind": "document"})["items"]], ["minutes.pdf"])
        self.assertEqual([a["id"] for a in self.manage("asset.list", {"words": "iron"})["items"]], [roof["id"]])
        self.assertEqual(len(self.manage("asset.list", {"top": True})["items"]), 1)
        with self.assertRaises(Invalid) as loop:
            self.manage("folder.update", {"id": photos["id"], "parent": church["id"]})
        self.assertEqual(loop.exception.fields, {"parent": "folder_loop"})
        with self.assertRaises(Conflict):
            self.manage("folder.remove", {"id": church["id"]})
        moved = self.manage("asset.update", {"id": roof["id"], "top": True, "caption": "March 2026"})
        self.assertIsNone(moved["folder"])
        self.manage("folder.remove", {"id": church["id"]})

    def test_what_another_package_uses_stays_until_released(self):
        roof = self.uploaded()
        page = self.id_of(self.shop)  # any id stands for the page
        with system_context(self.id_of(self.shop)) as ctx:
            media.use(ctx, roof["id"], "pages.page", page, "Home")
        shown = self.manage("asset.show", {"id": roof["id"]})
        self.assertEqual(shown["used_in"][0]["label"], "Home")
        self.assertEqual(self.manage("asset.list", {"unused": True})["items"], [])
        with self.assertRaises(Conflict) as used:
            self.manage("asset.remove", {"id": roof["id"]})
        self.assertEqual(used.exception.code, "asset_in_use")
        with system_context(self.id_of(self.shop)) as ctx:
            self.assertEqual(media.unuse(ctx, "pages.page", page), 1)
        self.manage("asset.remove", {"id": roof["id"]})
        with self.assertRaises(NotFound):
            self.manage("asset.show", {"id": roof["id"]})

    def test_a_place_never_reaches_another_places_library(self):
        roof = self.uploaded()
        other, elsewhere = self.owner("Other")
        with self.assertRaises(NotFound):
            self.manage("asset.show", {"id": roof["id"]}, other, elsewhere)
        with system_context(self.id_of(elsewhere)) as ctx:
            self.assertIsNone(media.asset(ctx, roof["id"]))
        with self.assertRaises(Invalid) as limit:
            self.manage("asset.upload", {"name": "run.exe", "content_type": "application/x-msdownload", "size": 4})
        self.assertIn("content_type", limit.exception.fields)
        with self.assertRaises(Conflict):  # a file is added once
            started = self.manage("asset.upload", {"name": "a.png", "content_type": "image/png", "size": 4})
            token = started["upload"]["url"].rsplit("/", 1)[-1]
            Links().receive(Upload("storage", token, io.BytesIO(b"\x89PNG"), 4, "image/png"))
            with system_context(self.id_of(self.shop)) as ctx:
                storage.finish(ctx, started["file"]["id"])
            self.manage("asset.add", {"file": started["file"]["id"]})
            self.manage("asset.add", {"file": started["file"]["id"]})

    def test_personal_data_stops_naming_the_uploader(self):
        self.uploaded()
        from siliconie.media.application import personal

        self.assertEqual(len(personal.export(None, self.boss.id)["uploads"]), 1)
        self.assertEqual(personal.erase(None, self.boss.id), 1)
        self.assertEqual(personal.export(None, self.boss.id)["uploads"], [])
