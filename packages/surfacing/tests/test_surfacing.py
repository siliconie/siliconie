import io
import tempfile
from datetime import timedelta
from pathlib import Path

from django.test import override_settings
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotEntitled, NotFound, Upload, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.geo.interface import api as geo

from siliconie.surfacing.application import personal
from siliconie.surfacing.domain import entities as e
from siliconie.surfacing.domain import rules
from siliconie.surfacing.infrastructure.store import trigrams
from support import SurfacingTestCase

ITEM = "inventory.item"


class Layers(LayerTests):
    package = "siliconie.surfacing"


class Rules(SurfacingTestCase):
    def test_the_same_product_is_found_by_barcode_or_name_brand_and_unit(self):
        self.assertEqual(rules.group_key("6 001234 567890", "Soda", "", ""), "b:6001234567890")
        self.assertEqual(rules.group_key("", "Coca  Cola 500ml", "Coca-Cola", "Bottle"),
                         rules.group_key("", "coca cola 500ML", "coca cola", "bottle"))
        self.assertEqual(rules.prefix_query("Sod 500, ml!"), "sod:* & 500:* & ml:*")

    def test_distances_and_scores(self):
        dar, moro = (-6.7924, 39.2083), (-6.8278, 37.6591)
        self.assertAlmostEqual(geo.distance_km(dar, moro), 171, delta=3)  # geo measures for surfacing
        now = timezone.now()
        old = e.Listing(id=None, container_id=None, source_type="x", source_id="1",
                        published_at=now - timedelta(days=14))
        new = e.Listing(id=None, container_id=None, source_type="x", source_id="2", published_at=now)
        w = e.Weights()
        self.assertGreater(rules.score(w, new, match=0, at=now, promoted=False),
                           rules.score(w, old, match=0, at=now, promoted=False))
        self.assertGreater(rules.score(w, old, match=0, at=now, promoted=True),
                           rules.score(w, new, match=0, at=now, promoted=False))


class Base(SurfacingTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")

    def manage(self, operation, data=None, token=None, org=None):
        return self.call(operation, data, token=token or self.boss_token, container=(org or self.org)["id"],
                         audience="manage")

    def item(self, title="Soda 500ml", price="1000", publish=True, token=None, org=None, **extra):
        made = self.manage("inventory.item.create", {"title": title, "base_price": price, **extra}, token=token,
                           org=org)
        if publish:
            self.manage("inventory.item.publish", {"id": made["id"]}, token=token, org=org)
        return made

    def listing(self, item, org=None):
        found = self.manage("surfacing.listing.list", {}, org=org)["items"]
        return next(x for x in found if x["source_id"] == str(item["id"]))

    def search(self, token=None, **data):
        return self.call("surfacing.search", data, token=token)["items"]

    def titles(self, token=None, **data):
        return [x["title"] for x in self.search(token=token, **data)]

    def market(self, item, org=None):
        listing = self.listing(item, org=org)
        return self.manage("surfacing.listing.publish", {"id": listing["id"], "space": "marketplace"}, org=org)

    def other_place(self, name="Mama Shop"):
        p, token, org = self.owner(name)
        return p, token, org


class Listing(Base):
    def test_a_published_item_goes_into_the_shop_and_into_the_marketplace_when_asked(self):
        soda = self.item(kind="physical", tags=["drinks"])
        listing = self.listing(soda)
        self.assertEqual((listing["status"], listing["spaces"], listing["price"]),
                         ("active", [{"space": "storefront", "scope": None}], "1000.00"))
        self.assertEqual(self.titles(space="storefront", places=[self.org["id"]]), ["Soda 500ml"])
        self.assertEqual(self.titles(), [])
        self.market(soda)
        self.assertEqual(self.titles(text="soda"), ["Soda 500ml"])
        again = self.manage("surfacing.listing.create", {"source_type": ITEM, "source_id": str(soda["id"])})
        self.assertEqual(again["id"], listing["id"])

    def test_a_draft_item_cannot_be_shown_and_a_place_lists_only_its_own_things(self):
        draft = self.item(title="Hidden", publish=False)
        self.assertEqual(self.manage("surfacing.listing.list", {})["items"], [])
        with self.assertRaises(Conflict) as caught:
            self.manage("surfacing.listing.create", {"source_type": ITEM, "source_id": str(draft["id"])})
        self.assertEqual(caught.exception.code, "source_not_listable")
        _, token, other = self.other_place()
        with self.assertRaises(NotFound):
            self.manage("surfacing.listing.create", {"source_type": ITEM, "source_id": str(draft["id"])},
                        token=token, org=other)
        with self.assertRaises(Invalid) as caught:
            self.manage("surfacing.listing.create", {"source_type": "nothing.here", "source_id": "1"})
        self.assertEqual(caught.exception.fields, {"source_type": "unknown_source"})

    def test_listings_follow_their_items(self):
        soda = self.item()
        self.market(soda)
        variant = self.manage("inventory.item.show", {"id": soda["id"]})["variants"][0]
        self.manage("inventory.variant.update", {"id": variant["id"], "base_price": "1200"})
        self.assertEqual(self.search(text="soda")[0]["price"], "1200.00")
        self.manage("inventory.item.update", {"id": soda["id"], "title": "Soda 1 litre"})
        self.assertEqual(self.titles(text="litre"), ["Soda 1 litre"])
        self.manage("inventory.item.archive", {"id": soda["id"]})
        self.assertEqual(self.titles(text="soda"), [])
        self.assertEqual(self.listing(soda)["status"], "archived")
        self.manage("inventory.item.publish", {"id": soda["id"]})
        self.assertEqual(self.titles(text="soda"), ["Soda 1 litre"])

    def test_tracked_items_say_whether_they_can_be_had(self):
        soda = self.item(tracked=True, opening="1")
        self.market(soda)
        self.assertTrue(self.search(text="soda")[0]["available"])
        variant = self.manage("inventory.item.show", {"id": soda["id"]})["variants"][0]
        self.manage("inventory.stock.move", {"variant": variant["id"], "kind": "waste", "quantity": "1"})
        self.assertFalse(self.search(text="soda")[0]["available"])
        self.assertEqual(self.search(text="soda", available=True), [])

    def test_withdrawn_from_everywhere_a_listing_is_a_draft_and_removing_it_leaves_the_item(self):
        soda = self.item()
        listing = self.listing(soda)
        out = self.manage("surfacing.listing.withdraw", {"id": listing["id"], "space": "storefront"})
        self.assertEqual((out["status"], out["spaces"]), ("draft", []))
        self.manage("surfacing.listing.remove", {"id": listing["id"]})
        self.assertEqual(self.manage("surfacing.listing.list", {})["items"], [])
        self.assertEqual(self.manage("inventory.item.show", {"id": soda["id"]})["status"], "active")

    def test_a_public_plan_is_listed_like_an_item_and_bought_through_commerce(self):
        plan = self.manage("subscriptions.plan.create", {"code": "gold", "name": "Gold membership", "price": "9000",
                                                          "currency": "TZS", "visibility": "public",
                                                          "description": "Members' prices all year"})
        found = next(x for x in self.manage("surfacing.listing.list", {})["items"]
                     if x["source_id"] == str(plan["id"]))
        self.assertEqual((found["source_type"], found["title"], found["price"], found["kind"]),
                         ("subscriptions.plan", "Gold membership", "9000.00", "subscription"))
        self.assertEqual(found["action"], {"via": "commerce", "offer_type": "subscriptions.plan",
                                           "offer": str(plan["id"])})
        self.assertEqual(self.titles(space="storefront", places=[self.org["id"]]), ["Gold membership"])
        self.manage("subscriptions.plan.update", {"id": plan["id"], "visibility": "members"})
        self.assertEqual(self.titles(space="storefront", places=[self.org["id"]]), [])
        hidden = self.manage("subscriptions.plan.create", {"code": "staff", "name": "Staff", "price": "1"})
        self.assertFalse(any(x["source_id"] == str(hidden["id"])
                             for x in self.manage("surfacing.listing.list", {})["items"]))

    def test_a_place_that_lists_by_hand_and_one_without_the_licence(self):
        self.manage("kernel.settings.set", {"key": "surfacing.auto_list", "value": False})
        soda = self.item()
        self.assertEqual(self.manage("surfacing.listing.list", {})["items"], [])
        self.manage("surfacing.listing.create", {"source_type": ITEM, "source_id": str(soda["id"]),
                                                 "spaces": [{"space": "marketplace"}]})
        self.assertEqual(self.titles(text="soda"), ["Soda 500ml"])
        self.manage("kernel.settings.set", {"key": "authority.entitlements.enforced", "value": True})
        registry.one("kernel.cache").clear()
        with self.assertRaises(NotEntitled):
            self.manage("surfacing.listing.create", {"source_type": ITEM, "source_id": str(soda["id"])})
        self.assertEqual(self.titles(text="soda"), ["Soda 500ml"])  # looking needs no licence


class Search(Base):
    def setUp(self):
        super().setUp()
        self.manage("kernel.settings.set", {"key": "surfacing.auto_marketplace", "value": True})
        grains = self.manage("inventory.category.create", {"name": "Grains"})
        food = self.manage("inventory.category.create", {"name": "Food"})
        self.manage("inventory.category.update", {"id": grains["id"], "parent": food["id"]})
        self.item("Rice 1kg", "3500", category=grains["id"], brand="Kilombero", tags=["staple"])
        self.item("Beans 1kg", "4000", category=grains["id"])
        self.item("Haircut", "5000", kind="service", details={"duration_minutes": 30})

    def test_words_match_as_the_start_of_longer_words_and_filters_narrow_it_down(self):
        self.assertEqual(self.titles(text="ric"), ["Rice 1kg"])
        self.assertEqual(self.titles(text="kilomb"), ["Rice 1kg"])
        self.assertEqual(set(self.titles(text="1kg")), {"Rice 1kg", "Beans 1kg"})
        self.assertEqual(set(self.titles(category="Food")), {"Rice 1kg", "Beans 1kg"})
        self.assertEqual(set(self.titles(category="Food / Grains")), {"Rice 1kg", "Beans 1kg"})
        self.assertEqual(self.titles(kinds=["service"]), ["Haircut"])
        self.assertEqual(set(self.titles(price_from="3600", price_to="5000")), {"Beans 1kg", "Haircut"})
        self.assertEqual(self.titles(text="staple"), ["Rice 1kg"])

    def test_typos_are_allowed_where_postgres_can(self):
        if not trigrams():
            self.skipTest("pg_trgm is not installed here")
        self.assertEqual(self.titles(text="haircutt"), ["Haircut"])

    def test_pages_and_suggestions(self):
        first = self.call("surfacing.search", {"limit": 2})
        second = self.call("surfacing.search", {"limit": 2, "offset": first["next"]})
        self.assertEqual((len(first["items"]), second["next"]), (2, None))
        self.assertEqual(len({x["id"] for x in first["items"] + second["items"]}), 3)
        self.assertEqual(self.call("surfacing.suggest", {"text": "be"})["items"], ["Beans 1kg"])

    def test_a_featured_listing_comes_first_and_shows_in_the_featured_row(self):
        curator, curator_token = self.person("Cora")
        self.grant_command(curator, "curator")
        beans = self.search(text="beans")[0]
        top = self.call("surfacing.promotion.create", {"listing": beans["id"]}, token=curator_token,
                        audience="platform")
        self.assertEqual(self.search(text="1kg")[0]["title"], "Beans 1kg")
        self.assertTrue(self.search(text="1kg")[0]["promoted"])
        self.assertEqual([x["title"] for x in self.call("surfacing.featured", {})["items"]], ["Beans 1kg"])
        self.call("surfacing.promotion.update", {"id": top["id"],
                                                 "ends_at": (timezone.now() - timedelta(seconds=1)).isoformat(),
                                                 "starts_at": (timezone.now() - timedelta(days=1)).isoformat()},
                  token=curator_token, audience="platform")
        self.assertEqual(self.call("surfacing.featured", {})["items"], [])
        with self.assertRaises(Forbidden):
            self.call("surfacing.promotion.create", {"listing": beans["id"]}, token=self.asha_token,
                      audience="platform")

    def test_what_people_save_and_rate_weighs_in(self):
        rice = self.search(text="rice")[0]
        self.call("engagement.bookmark", {"target_type": e.LISTING, "target_id": str(rice["id"])},
                  token=self.asha_token)
        self.call("engagement.rate", {"target_type": e.LISTING, "target_id": str(rice["id"]), "value": 4},
                  token=self.asha_token)
        opened = self.call("surfacing.listing.open", {"id": rice["id"]})
        self.assertEqual((opened["rating"], opened["ratings"]), ("4.00", 1))
        self.assertEqual(self.call("surfacing.feed", {"feed": "popular"})["items"][0]["title"], "Rice 1kg")
        self.assertEqual(self.call("surfacing.listing.open", {"id": rice["id"]})["views"], 1)


class Places(Base):
    def test_the_same_product_from_several_places_is_one_result_with_the_lowest_price(self):
        self.manage("kernel.settings.set", {"key": "surfacing.auto_marketplace", "value": True})
        self.item("Coca-Cola 500ml", "1200", barcode="5449000000996")
        _, token, other = self.other_place()
        self.manage("kernel.settings.set", {"key": "surfacing.auto_marketplace", "value": True}, token=token,
                    org=other)
        self.item("Coke 500 ml bottle", "1000", barcode="5449000000996", token=token, org=other)
        grouped = self.search(text="500", group=True)
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]["sellers"], {"count": 2, "lowest": "1000.00"})
        self.assertEqual(len(self.search(text="500")), 2)
        opened = self.call("surfacing.listing.open", {"id": grouped[0]["id"]})
        self.assertEqual(len(opened["elsewhere"]), 1)

    def test_near_me_uses_the_shop_s_place_on_the_map(self):
        self.manage("kernel.settings.set", {"key": "surfacing.auto_marketplace", "value": True})
        self.item("Rice 1kg", "3500")
        shop = self.manage("surfacing.storefront.update", {"name": "Boss Store", "city": "Dar es Salaam",
                                                           "latitude": -6.7924, "longitude": 39.2083})
        self.assertEqual(shop["city"], "Dar es Salaam")
        near = self.call("surfacing.feed", {"feed": "near", "latitude": -6.80, "longitude": 39.21})["items"]
        self.assertEqual((near[0]["title"], near[0]["city"]), ("Rice 1kg", "Dar es Salaam"))
        self.assertLess(near[0]["distance_km"], 2)
        far = self.search(latitude=-3.37, longitude=36.68, within_km=50)  # Arusha
        self.assertEqual(far, [])
        with self.assertRaises(Invalid):
            self.manage("surfacing.storefront.update", {"latitude": 95, "longitude": 0})

    def test_a_shop_page_with_its_collections(self):
        rice = self.item("Rice 1kg", "3500")
        beans = self.item("Beans 1kg", "4000")
        ids = [self.listing(beans)["id"], self.listing(rice)["id"]]
        self.manage("surfacing.collection.create", {"title": "Staples", "listings": ids})
        page = self.call("surfacing.storefront.open", {"id": self.org["id"]})
        self.assertEqual(page["name"], self.org["name"])
        self.assertEqual([x["title"] for x in page["collections"][0]["listings"]], ["Beans 1kg", "Rice 1kg"])
        self.assertEqual({x["title"] for x in page["listings"]}, {"Beans 1kg", "Rice 1kg"})
        _, token, other = self.other_place()
        with self.assertRaises(Invalid):
            self.manage("surfacing.collection.create", {"title": "Theirs", "listings": ids}, token=token, org=other)

    def upload(self, operation, finish, name="a.png", content_type="image/png", data=b"\x89PNG"):
        from siliconie.storage.infrastructure.bridge import Links

        started = self.manage(operation, {"name": name, "content_type": content_type, "size": len(data)})
        key = started["upload"]["url"].rsplit("/", 1)[-1]
        Links().receive(Upload("storage", key, io.BytesIO(data), len(data), content_type))
        self.manage(finish, {"file": started["file"]["id"]})
        return started["file"]["id"]

    def test_listings_show_their_item_s_media_and_their_own_branding(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        disk = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        disk.enable()
        self.addCleanup(disk.disable)
        red = self.upload("inventory.media.upload", "inventory.upload.finish")
        clip = self.upload("inventory.media.upload", "inventory.upload.finish", "a.mp4", "video/mp4", b"\x00")
        shirt = self.item("Shirt", "9000", options=[{"name": "colour", "values": ["Red", "Blue"]}],
                          variants=[{"options": {"colour": c}, "base_price": "9000"} for c in ("Red", "Blue")],
                          media=[{"file": red, "match": {"colour": "Red"}}, {"file": clip, "caption": "Worn"}])
        listing = self.listing(shirt)
        shown = self.call("surfacing.listing.open", {"id": listing["id"]})
        self.assertEqual([(m["file"], m["kind"], m["match"]) for m in shown["media"]],
                         [(red, "image", {"colour": "Red"}), (clip, "video", {})])
        self.assertTrue(all(m["url"] for m in shown["media"]))
        banner = self.upload("surfacing.media.upload", "surfacing.upload.finish")
        promo = self.upload("surfacing.media.upload", "surfacing.upload.finish", "p.mp4", "video/mp4", b"\x00")
        self.manage("surfacing.listing.branding", {"id": listing["id"], "media": [
            {"file": promo, "caption": "Our shirts"}, {"file": banner, "match": {"colour": "Blue"}},
            {"file": red}]})  # the item's own may be reused
        shown = self.call("surfacing.listing.open", {"id": listing["id"]})
        self.assertEqual([(m["file"], m["kind"]) for m in shown["branding"]],
                         [(promo, "video"), (banner, "image"), (red, "image")])
        self.manage("surfacing.storefront.update", {"media": [{"file": banner, "caption": "Welcome"}]})
        page = self.call("surfacing.storefront.open", {"id": self.org["id"]})
        self.assertEqual([(m["file"], m["caption"]) for m in page["media"]], [(banner, "Welcome")])
        _, token, other = self.other_place()
        with self.assertRaises(Invalid):  # another place's files cannot be used
            self.manage("surfacing.storefront.update", {"media": [{"file": banner}]}, token=token, org=other)
        with self.assertRaises(Invalid):
            self.manage("surfacing.listing.branding", {"id": listing["id"], "media": [{"file": banner,
                                                                                      "match": {"": "x"}}]})

    def test_a_community_s_listings_are_for_its_members(self):
        from siliconie.container.interface import api as containers

        soda = self.item()
        community = self.workspace(self.asha_token, "Neighbours")
        listing = self.listing(soda)
        with self.assertRaises(Forbidden):
            self.manage("surfacing.listing.publish", {"id": listing["id"], "space": "community",
                                                      "scope": str(community["id"])})
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(community["id"]) as ctx:
                containers.admit(ctx, community["id"], self.boss.id)
        self.settle()
        registry.one("kernel.cache").clear()
        self.manage("surfacing.listing.publish", {"id": listing["id"], "space": "community",
                                                  "scope": str(community["id"])})
        here = {"space": "community", "scope": str(community["id"])}
        self.assertEqual(self.titles(token=self.asha_token, **here), ["Soda 500ml"])
        _, stranger_token = self.person("Stranger")
        with self.assertRaises(Forbidden):
            self.search(token=stranger_token, **here)
        with self.assertRaises(Forbidden):
            self.search(**here)


class Feeds(Base):
    def setUp(self):
        super().setUp()
        self.manage("kernel.settings.set", {"key": "surfacing.auto_marketplace", "value": True})
        cat = self.manage("inventory.category.create", {"name": "Drinks"})
        self.soda = self.item("Soda", "1000", category=cat["id"])
        self.juice = self.item("Juice", "1500", category=cat["id"])
        self.bread = self.item("Bread", "2000")

    def test_new_first_and_similar(self):
        self.assertEqual([x["title"] for x in self.call("surfacing.feed", {"feed": "new"})["items"]],
                         ["Bread", "Juice", "Soda"])
        soda = self.listing(self.soda)
        similar = self.call("surfacing.feed", {"feed": "similar", "listing": soda["id"]})["items"]
        self.assertEqual([x["title"] for x in similar], ["Juice"])

    def test_following_and_for_you_are_for_people_signed_in(self):
        with self.assertRaises(Forbidden):
            self.call("surfacing.feed", {"feed": "following"})
        self.assertEqual(self.call("surfacing.feed", {"feed": "following"}, token=self.asha_token)["items"], [])
        self.call("engagement.follow", {"target_type": e.SHOP, "target_id": str(self.org["id"])},
                  token=self.asha_token)
        following = self.call("surfacing.feed", {"feed": "following"}, token=self.asha_token)["items"]
        self.assertEqual(len(following), 3)
        soda = self.listing(self.soda)
        self.call("engagement.bookmark", {"target_type": e.LISTING, "target_id": str(soda["id"])},
                  token=self.asha_token)
        for_you = self.call("surfacing.feed", {"feed": "for_you"}, token=self.asha_token)["items"]
        self.assertEqual([x["title"] for x in for_you], ["Juice"])


class Curating(Base):
    def test_a_curator_takes_a_listing_down_and_puts_it_back(self):
        self.manage("kernel.settings.set", {"key": "surfacing.auto_marketplace", "value": True})
        soda = self.item()
        curator, token = self.person("Cora")
        self.grant_command(curator, "curator")
        listing = self.listing(soda)
        out = self.call("surfacing.listing.take_down", {"id": listing["id"], "reason": "Counterfeit"},
                        token=token, audience="platform")
        self.assertEqual(out["status"], "removed")
        self.assertEqual(self.titles(text="soda"), [])
        self.assertEqual(self.listing(soda)["reason"], "Counterfeit")
        with self.assertRaises(NotFound):
            self.call("surfacing.listing.open", {"id": listing["id"]})
        with self.assertRaises(Conflict):
            self.manage("surfacing.listing.publish", {"id": listing["id"], "space": "marketplace"})
        self.manage("inventory.item.update", {"id": soda["id"], "title": "Soda 2"})  # stays down
        self.assertEqual(self.listing(soda)["status"], "removed")
        self.call("surfacing.listing.restore", {"id": listing["id"]}, token=token, audience="platform")
        self.assertEqual(self.titles(text="soda"), ["Soda 2"])

    def test_platform_collections_and_personal_data(self):
        self.manage("kernel.settings.set", {"key": "surfacing.auto_marketplace", "value": True})
        self.manage("kernel.settings.set", {"key": "surfacing.auto_list", "value": False})
        soda = self.item()
        made = self.manage("surfacing.listing.create", {"source_type": ITEM, "source_id": str(soda["id"]),
                                                        "spaces": [{"space": "marketplace"}]})
        curator, token = self.person("Cora")
        self.grant_command(curator, "curator")
        picked = self.call("surfacing.curated.create", {"title": "Back to school", "listings": [made["id"]]},
                           token=token, audience="platform")
        opened = self.call("surfacing.collection.open", {"id": picked["id"]})
        self.assertEqual([x["title"] for x in opened["listings"]], ["Soda 500ml"])
        with system_context(self.root.id) as ctx:
            self.assertEqual(len(personal.export(ctx, self.boss.id)["listings_made"]), 1)
            self.assertEqual(personal.erase(ctx, self.boss.id), 1)
            self.assertEqual(personal.export(ctx, self.boss.id)["listings_made"], [])
