import io
import json
import tempfile
from pathlib import Path

from django.core.serializers.json import DjangoJSONEncoder
from django.test import override_settings

from siliconie.kernel import Conflict, Credentials, Invalid, NotFound, Request, Upload, execute
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.storage.infrastructure.bridge import Links
from siliconie.storage.interface import api as storage

from support import PagesTestCase


class Layers(LayerTests):
    package = "siliconie.pages"


class Attacks(AttackTests):
    packages = ["pages"]


class SiteTests(PagesTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)
        self.boss, self.church = self.owner("Pastor")

    def manage(self, op, data=None, who=None):
        return self.call(f"pages.{op}", data, who or self.boss, self.church)

    def public(self, op, data):
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation=f"pages.public.{op}", input={"place": str(self.id_of(self.church)), **data},
                                  container=self.root.id, audience="member",
                                  credentials=Credentials({}, "198.51.100.7")))
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))

    def built(self):
        self.manage("site.create", {"title": "Grace Church", "tagline": "All are welcome"})
        home = self.manage("page.add", {"title": "Welcome", "slug": "home", "body": "# Karibu"})
        about = self.manage("page.add", {"title": "About us", "slug": "about", "menu": True, "body": "Our story"})
        team = self.manage("page.add", {"title": "Our team", "slug": "team", "parent": about["id"],
                                        "summary": "Who serves"})
        self.manage("page.add", {"type": "link", "title": "Give", "url": "https://give.example.org"})
        self.manage("site.update", {"home": home["id"]})
        return home, about, team

    def test_drafts_stay_hidden_until_published_and_the_public_reads_the_published_site(self):
        home, about, team = self.built()
        with self.assertRaises(NotFound):
            self.public("page", {"path": ""})
        site = self.manage("site.publish")
        self.assertEqual((site["status"], site["unpublished_changes"]), ("live", False))

        front = self.public("site", {})
        self.assertEqual(front["menu"], [{"title": "About us", "path": "about"},
                                         {"title": "Give", "url": "https://give.example.org"}])
        self.assertEqual(self.public("page", {"path": ""})["body"], "# Karibu")
        shown = self.public("page", {"path": "about"})
        self.assertEqual(shown["children"], [{"title": "Our team", "path": "about/team", "summary": "Who serves"}])
        self.assertEqual(self.public("page", {"path": "/about/team/"})["title"], "Our team")

        self.manage("page.update", {"id": about["id"], "body": "Our story since 1990"})
        self.assertTrue(self.manage("site.show")["unpublished_changes"])
        self.assertEqual(self.public("page", {"path": "about"})["body"], "Our story")  # not yet published
        changed = self.manage("site.compare")
        self.assertEqual([x["title"] for x in changed["items"]], ["About us"])
        self.manage("site.publish")
        self.assertEqual(self.public("page", {"path": "about"})["body"], "Our story since 1990")

        self.manage("site.offline")
        with self.assertRaises(NotFound):
            self.public("site", {})
        self.manage("site.online")
        self.assertEqual(self.public("site", {})["title"], "Grace Church")

    def test_addresses_are_checked_and_the_home_page_stays(self):
        home, about, team = self.built()
        with self.assertRaises(Invalid) as taken:
            self.manage("page.add", {"title": "Again", "slug": "about"})
        self.assertEqual(taken.exception.fields, {"slug": "slug_taken"})
        self.manage("page.add", {"title": "Team page", "slug": "people", "parent": about["id"]})
        with self.assertRaises(Invalid) as bad:
            self.manage("page.add", {"title": "Bad", "slug": "Not OK!"})
        self.assertEqual(bad.exception.fields, {"slug": "invalid_slug"})
        with self.assertRaises(Invalid) as link:
            self.manage("page.add", {"type": "link", "title": "X", "url": "javascript:alert(1)"})
        self.assertEqual(link.exception.fields, {"url": "invalid_link_address"})
        with self.assertRaises(Conflict) as home_stays:
            self.manage("page.remove", {"id": home["id"]})
        self.assertEqual(home_stays.exception.code, "page_is_home")
        moved = self.manage("page.update", {"id": team["id"], "top": True})
        self.assertIn("about", [p["path"] for p in self.manage("site.show")["pages"]])
        self.assertIsNotNone(moved["revision"])
        self.assertIn("team", [p["path"] for p in self.manage("site.show")["pages"]])

    def test_history_keeps_every_save_and_restores_an_earlier_draft(self):
        home, about, team = self.built()
        before = self.manage("site.show")["revision"]
        self.manage("page.remove", {"id": about["id"]})
        self.assertNotIn("about", [p["path"] for p in self.manage("site.show")["pages"]])
        history = self.manage("site.history")["items"]
        self.assertEqual(len(history), 5)  # four pages and links added, one removed
        self.manage("site.restore", {"revision": before})
        self.assertIn("about/team", [p["path"] for p in self.manage("site.show")["pages"]])
        with self.assertRaises(Conflict):  # someone saved since you looked
            self.manage("page.update", {"id": about["id"], "title": "Who we are", "seen": before})

    def test_pictures_come_from_the_media_library_and_are_noted_as_used(self):
        self.manage("site.create", {"title": "Grace Church"})
        started = self.call("media.asset.upload", {"name": "roof.png", "content_type": "image/png", "size": 4},
                            self.boss, self.church)
        token = started["upload"]["url"].rsplit("/", 1)[-1]
        Links().receive(Upload("storage", token, io.BytesIO(b"\x89PNG"), 4, "image/png"))
        with system_context(self.id_of(self.church)) as ctx:
            storage.finish(ctx, started["file"]["id"])
        roof = self.call("media.asset.add", {"file": started["file"]["id"], "alt": "The new roof"}, self.boss,
                         self.church)
        home = self.manage("page.add", {"title": "Welcome", "slug": "home", "image": roof["id"]})
        self.manage("site.update", {"home": home["id"]})
        self.manage("site.publish")
        picture = self.public("page", {})["picture"]
        self.assertEqual(picture["alt"], "The new roof")
        self.assertTrue(picture["url"])
        used = self.call("media.asset.show", {"id": roof["id"]}, self.boss, self.church)["used_in"]
        self.assertEqual(used[0]["kind"], "pages.site")

    def test_publishing_needs_a_home_page_and_editors_cannot_publish(self):
        self.manage("site.create", {"title": "Grace Church"})
        with self.assertRaises(Conflict) as empty:
            self.manage("site.publish")
        self.assertEqual(empty.exception.code, "no_pages")
        self.manage("page.add", {"title": "Welcome", "slug": "home"})
        with self.assertRaises(Conflict) as home:
            self.manage("site.publish")
        self.assertEqual(home.exception.code, "choose_a_home_page")
        writer = self.person("Writer")
        self.join(writer, self.church)
        self.grant(writer, "editor", self.church)
        self.manage("page.add", {"title": "News", "slug": "news"}, writer)
        from siliconie.kernel import Forbidden

        with self.assertRaises(Forbidden):
            self.manage("site.publish", who=writer)
        with self.assertRaises(Conflict):
            self.manage("site.create", {"title": "Another"})

    def test_a_site_is_shared_as_a_template_and_starts_another_place_s_site(self):
        home, about, team = self.built()
        site = self.manage("site.show")
        shared = self.call("templates.template.create", {"kind": "pages.site", "name": "Church website",
                                                         "visibility": "everyone", "source": site["id"]},
                           self.boss, self.church)
        self.assertEqual(len(shared["draft"]["items"]), 4)
        self.call("templates.template.publish", {"id": shared["id"]}, self.boss, self.church)

        other, chapel = self.owner("Deacon")
        made = self.call("templates.template.make", {"template": shared["id"], "name": "Hope Chapel"}, other, chapel)
        self.assertEqual(made["label"], "Hope Chapel")
        theirs = self.call("pages.site.show", None, other, chapel)
        self.assertEqual(sorted(p["path"] for p in theirs["pages"] if p["type"] == "page"),
                         ["about", "about/team", "home"])
        self.assertIsNotNone(theirs["home"])
        self.assertEqual(theirs["status"], "draft")  # they publish when ready
        with self.assertRaises(Conflict) as twice:
            self.call("templates.template.make", {"template": shared["id"]}, other, chapel)
        self.assertEqual(twice.exception.code, "site_exists")
