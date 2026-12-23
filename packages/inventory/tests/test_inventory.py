import io
import tempfile
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from django.test import override_settings
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, Upload, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.inventory.application import personal
from siliconie.inventory.domain import rules
from siliconie.inventory.interface import api as inventory
from support import InventoryTestCase

EXPIRE, WARN = "inventory.reservation.expire", "inventory.batch.warn"


class Layers(LayerTests):
    package = "siliconie.inventory"


class Base(InventoryTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def manage(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.boss_token, container=self.org["id"],
                         audience="manage")

    def item(self, **extra):
        data = {"title": "Soda 500ml", "base_price": "1000", "tax_rate": "18", "cost": "700", **extra}
        return self.manage("inventory.item.create", data)

    def tracked(self, opening="10", **extra):
        return self.item(tracked=True, opening=opening, reorder_level="3", **extra)

    @contextmanager
    def there(self):
        """The place, as the system; its events are delivered afterwards."""
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                yield ctx
        self.settle()

    def keeper(self, name="Kibo"):
        from siliconie.container.interface import api as containers

        p, token = self.person(name)
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                containers.admit(ctx, self.org["id"], p.id)
        self.settle()
        self.grant_command(p, "stock_keeper", self.org["id"])
        registry.one("kernel.cache").clear()
        return p, token

    def inbox(self, token):
        """What inventory told the person; the notice of a role they were given is left out."""
        return [n["title"] for n in self.call("notifications.inbox.list", token=token)["items"]
                if not n["type"].startswith("authority.")]

    def upload(self, operation, name="a.png", content_type="image/png", data=b"\x89PNG"):
        from siliconie.storage.infrastructure.bridge import Links

        started = self.manage(operation, {"name": name, "content_type": content_type, "size": len(data)})
        key = started["upload"]["url"].rsplit("/", 1)[-1]
        Links().receive(Upload("storage", key, io.BytesIO(data), len(data), content_type))
        self.manage("inventory.upload.finish", {"file": started["file"]["id"]})
        return started["file"]["id"]

    def run_jobs_at(self, when):
        from siliconie.kernel import jobs
        from unittest import mock

        with mock.patch("django.utils.timezone.now", return_value=when), \
                mock.patch("siliconie.inventory.application.stock.now", return_value=when):
            with self.captureOnCommitCallbacks(execute=True):
                jobs.run_due(100)
        self.settle()


class Rules(InventoryTestCase):
    def test_a_total_is_the_discounted_base_taxed_plus_transport(self):
        from decimal import Decimal as D

        self.assertEqual(rules.total(D("1000"), D("10"), D("18"), D("500")), D("1562.00"))
        self.assertEqual(rules.total(D("999.99"), D("0"), D("0"), D("0")), D("999.99"))

    def test_stock_leaves_the_batch_that_expires_first(self):
        from datetime import date
        from decimal import Decimal as D
        from uuid import uuid4

        from siliconie.inventory.domain.entities import Batch

        late = Batch(id=uuid4(), variant_id=uuid4(), container_id=uuid4(), lot="L2", expiry_date=date(2027, 6, 1),
                     on_hand=D("5"))
        soon = Batch(id=uuid4(), variant_id=late.variant_id, container_id=late.container_id, lot="L1",
                     expiry_date=date(2027, 1, 1), on_hand=D("3"))
        taken = rules.first_expiring([late, soon], D("4"))
        self.assertEqual([(b.lot, q) for b, q in taken], [("L1", D("3")), ("L2", D("1"))])
        taken = rules.first_expiring([late, soon], D("10"))  # more than there is: the last batch goes below zero
        self.assertEqual([(b.lot, q) for b, q in taken], [("L1", D("3")), ("L2", D("7"))])


class Catalogue(Base):
    def test_a_place_has_a_main_inventory_and_may_add_others_removed_only_when_empty(self):
        found = self.manage("inventory.inventory.list")["items"]
        self.assertEqual([(i["name"], i["main"]) for i in found], [("Main", True)])
        self.assertEqual(found[0]["id"], str(rules.main_inventory_id(self.org["id"])))
        store = self.manage("inventory.inventory.create", {"name": "Warehouse"})
        with self.assertRaises(Conflict) as caught:
            self.manage("inventory.inventory.create", {"name": "warehouse"})
        self.assertEqual(caught.exception.code, "inventory_name_taken")
        self.item(inventory=store["id"])
        with self.assertRaises(Conflict) as caught:
            self.manage("inventory.inventory.remove", {"id": store["id"]})
        self.assertEqual(caught.exception.code, "inventory_not_empty")
        with self.assertRaises(Conflict) as caught:
            self.manage("inventory.inventory.remove", {"id": found[0]["id"]})
        self.assertEqual(caught.exception.code, "main_inventory")

    def test_removing_a_category_moves_its_children_and_items_up(self):
        drinks = self.manage("inventory.category.create", {"name": "Drinks"})
        soft = self.manage("inventory.category.create", {"name": "Soft drinks", "parent": drinks["id"]})
        item = self.item(category=soft["id"])
        with self.assertRaises(Conflict) as caught:
            self.manage("inventory.category.update", {"id": drinks["id"], "parent": soft["id"]})
        self.assertEqual(caught.exception.code, "category_too_deep")
        out = self.manage("inventory.category.remove", {"id": soft["id"]})
        self.assertEqual(out["items_moved"], 1)
        self.assertEqual(self.manage("inventory.item.show", {"id": item["id"]})["category"], drinks["id"])

    def test_categories_go_at_most_eight_levels_deep(self):
        parent = None
        for i in range(8):
            parent = self.manage("inventory.category.create", {"name": f"L{i}", "parent": parent})["id"]
        with self.assertRaises(Conflict):
            self.manage("inventory.category.create", {"name": "L8", "parent": parent})

    def test_items_carry_the_place_s_own_fields(self):
        self.manage("inventory.field.create", {"key": "dosage_form", "label": "Dosage form", "kind": "choice",
                                               "choices": ["Tablet", "Syrup"]})
        self.manage("inventory.field.create", {"key": "strength_mg", "label": "Strength (mg)", "kind": "number"})
        item = self.item(attributes={"dosage_form": "Tablet", "strength_mg": "500"})
        self.assertEqual(item["attributes"], {"dosage_form": "Tablet", "strength_mg": "500"})
        with self.assertRaises(Invalid) as caught:
            self.item(attributes={"dosage_form": "Powder"})
        self.assertEqual(caught.exception.fields, {"attributes.dosage_form": "invalid"})
        with self.assertRaises(Invalid) as caught:
            self.item(attributes={"colour": "red"})
        self.assertEqual(caught.exception.fields, {"attributes.colour": "not_a_field"})


class Items(Base):
    def test_a_price_s_total_is_worked_out_and_every_change_is_kept(self):
        item = self.item(discount_percent="10", transport="50")
        v = item["variants"][0]
        self.assertEqual((v["price"], v["cost"], item["status"]), ("1112.00", "700.00", "draft"))
        self.manage("inventory.variant.update", {"id": v["id"], "base_price": "1200", "note": "New supplier"})
        history = self.manage("inventory.price.history", {"id": v["id"]})["items"]
        self.assertEqual([h["price"] for h in history], ["1324.40", "1112.00"])
        self.assertEqual(history[0]["note"], "New supplier")

    def test_a_stock_keeper_counts_stock_but_never_sees_costs_or_changes_the_catalogue(self):
        item = self.tracked()
        kibo, kibo_token = self.keeper()
        shown = self.manage("inventory.item.show", {"id": item["id"]}, token=kibo_token)
        self.assertNotIn("cost", shown["variants"][0])
        self.manage("inventory.stock.count", {"variant": shown["variants"][0]["id"], "quantity": "8"},
                    token=kibo_token)
        with self.assertRaises(Forbidden):
            self.manage("inventory.variant.update", {"id": shown["variants"][0]["id"], "base_price": "1"},
                        token=kibo_token)
        with self.assertRaises(Forbidden):
            self.manage("inventory.stock.value", token=kibo_token)

    def test_variants_follow_the_item_s_options_and_never_repeat(self):
        item = self.item(title="T-shirt", options=[{"name": "size", "values": ["S", "M"]}],
                         variants=[{"options": {"size": "S"}, "base_price": "15000", "sku": "TS-S"},
                                   {"options": {"size": "M"}, "base_price": "16000", "sku": "TS-M"}])
        self.assertEqual([(v["options"], v["price"]) for v in item["variants"]],
                         [({"size": "S"}, "15000.00"), ({"size": "M"}, "16000.00")])
        self.assertEqual((item["price"], item["price_to"]), ("15000.00", "16000.00"))
        with self.assertRaises(Conflict) as caught:
            self.manage("inventory.variant.create", {"item": item["id"], "options": {"size": "S"}})
        self.assertEqual(caught.exception.code, "variant_duplicate")
        with self.assertRaises(Invalid) as caught:
            self.item(title="Other", sku="TS-S")
        self.assertEqual(caught.exception.fields, {"sku": "sku_taken"})
        item = self.manage("inventory.item.update", {"id": item["id"], "options": [
            {"name": "size", "values": ["S", "M"]}, {"name": "colour", "values": ["Red", "Blue"]}]})
        self.assertEqual([v["options"] for v in item["variants"]],
                         [{"size": "S", "colour": "Red"}, {"size": "M", "colour": "Red"}])
        added = self.manage("inventory.variant.create", {"item": item["id"],
                                                         "options": {"size": "S", "colour": "Blue"}})
        self.assertEqual(added["variants"][-1]["price"], "15000.00")  # priced like the default

    def test_a_draft_is_removed_but_an_item_with_history_is_archived(self):
        draft = self.item()
        self.manage("inventory.item.remove", {"id": draft["id"]})
        with self.assertRaises(NotFound):
            self.manage("inventory.item.show", {"id": draft["id"]})
        moved = self.tracked()
        with self.assertRaises(Conflict) as caught:
            self.manage("inventory.item.remove", {"id": moved["id"]})
        self.assertEqual(caught.exception.code, "item_has_history")
        self.manage("inventory.item.publish", {"id": moved["id"]})
        self.assertEqual(self.manage("inventory.item.archive", {"id": moved["id"]})["status"], "archived")

    def test_pictures_are_the_place_s_uploads_for_items(self):
        picture = self.upload("inventory.picture.upload")
        item = self.item(pictures=[picture])
        self.assertEqual((item["pictures"], item["picture"]), ([picture], picture))
        with self.assertRaises(Invalid):
            self.item(pictures=["00000000-0000-0000-0000-000000000000"])

    def test_staff_who_did_not_upload_a_picture_get_its_link(self):
        picture = self.upload("inventory.picture.upload")
        self.item(pictures=[picture])
        kibo, kibo_token = self.keeper()
        with self.assertRaises(NotFound):
            self.call("storage.file.link", {"id": picture}, token=kibo_token, container=self.org["id"])
        other = "00000000-0000-0000-0000-000000000000"
        links = self.manage("inventory.picture.links", {"files": [picture, other]}, token=kibo_token)["links"]
        self.assertEqual(list(links), [picture])
        self.assertIn("/storage/", links[picture])

    def test_a_copy_is_a_draft_without_skus_or_stock(self):
        item = self.tracked(sku="SODA")
        copy = self.manage("inventory.item.duplicate", {"id": item["id"]})
        self.assertEqual((copy["title"], copy["status"], copy["variants"][0]["sku"], copy["variants"][0]["on_hand"]),
                         ("Soda 500ml (copy)", "draft", "", "0"))

    def test_services_and_physical_goods_keep_their_own_details(self):
        cut = self.item(title="Haircut", kind="service", details={"duration_minutes": 30, "where": "on_site"},
                        tracked=True)
        self.assertEqual((cut["details"], cut["tracked"]), ({"duration_minutes": 30, "where": "on_site"}, False))
        with self.assertRaises(Invalid):
            self.item(title="Box", details={"duration_minutes": 30})
        box = self.item(title="Box", details={"weight_grams": 1200})
        self.assertEqual(box["details"], {"weight_grams": 1200})

    def test_rows_are_imported_and_exported(self):
        out = self.manage("inventory.item.import", {"rows": [
            {"title": "Rice 1kg", "category": "Food / Grains", "sku": "RICE", "base_price": "3500", "tracked": "yes",
             "on_hand": "20", "cost": "2800"},
            {"title": "Beans 1kg", "category": "Food / Grains", "sku": "BEANS", "base_price": "abc"},
            {"title": "Rice 1kg", "sku": "RICE", "base_price": "3600"},
        ]})
        self.assertEqual((out["made"], out["skipped"], out["errors"]),
                         (1, 1, [{"row": 1, "fields": {"base_price": "invalid_price"}}]))
        out = self.manage("inventory.item.import", {"rows": [{"title": "Rice 1kg", "sku": "RICE",
                                                              "base_price": "3600"}], "existing": "update"})
        self.assertEqual(out["updated"], 1)
        rows = self.manage("inventory.item.export")["rows"]
        self.assertEqual([(r["title"], r["category"], r["base_price"], r["on_hand"], r["cost"]) for r in rows],
                         [("Rice 1kg", "Food / Grains", "3600.00", "20", "2800.00")])


class Stock(Base):
    def test_stock_moves_through_an_append_only_ledger_and_low_and_out_are_told_once(self):
        kibo, kibo_token = self.keeper()
        v = self.tracked(opening="5")["variants"][0]
        self.manage("inventory.stock.move", {"variant": v["id"], "kind": "waste", "quantity": "2"})
        self.manage("inventory.stock.move", {"variant": v["id"], "kind": "waste", "quantity": "0.5"})
        self.manage("inventory.stock.count", {"variant": v["id"], "quantity": "0"})
        ledger = self.manage("inventory.stock.ledger", {"variant": v["id"]})["items"]
        self.assertEqual([(m["kind"], m["delta"], m["balance_after"]) for m in ledger],
                         [("count", "-2.5", "0"), ("waste", "-0.5", "2.5"), ("waste", "-2", "3"),
                          ("opening", "5", "5")])
        self.assertEqual(self.inbox(kibo_token), ["Out of stock: Soda 500ml", "Running low: Soda 500ml"])
        self.manage("inventory.stock.move", {"variant": v["id"], "kind": "receipt", "quantity": "12"})
        self.assertEqual(self.manage("inventory.item.list", {"stock": "out"})["items"], [])

    def test_stock_goes_below_zero_unless_the_place_refuses(self):
        v = self.tracked(opening="1")["variants"][0]
        listed = self.manage("inventory.item.list")["items"][0]
        self.assertEqual(listed["variant"], v["id"])  # what a till sells
        item_id = listed["id"]
        self.manage("inventory.item.publish", {"id": item_id})
        with self.there() as ctx:
            inventory.commit(ctx, "sale:1", [{"variant": v["id"], "quantity": "3"}])
        self.assertEqual(self.manage("inventory.item.show", {"id": item_id})["variants"][0]["on_hand"], "-2")
        self.manage("kernel.settings.set", {"key": "inventory.refuse_when_out", "value": True})
        with self.assertRaises(Conflict) as caught:
            with self.there() as ctx:
                inventory.reserve(ctx, [{"variant": v["id"], "quantity": "1"}], "order:2")
        self.assertEqual(caught.exception.code, "out_of_stock")

    def test_a_reservation_holds_stock_until_it_is_committed_or_runs_out(self):
        item = self.tracked(opening="10")
        self.manage("inventory.item.publish", {"id": item["id"]})
        v = item["variants"][0]["id"]
        with self.there() as ctx:
            held = inventory.reserve(ctx, [{"variant": v, "quantity": "4"}], "order:1", minutes=15)
            again = inventory.reserve(ctx, [{"variant": v, "quantity": "4"}], "order:1", minutes=15)
        self.assertEqual(len(held), 1)
        self.assertEqual(held[0]["id"], again[0]["id"])
        shown = self.manage("inventory.item.show", {"id": item["id"]})["variants"][0]
        self.assertEqual((shown["on_hand"], shown["reserved"], shown["available"]), ("10", "4", "6"))
        with self.there() as ctx:
            inventory.reserve(ctx, [{"variant": v, "quantity": "2"}], "order:2", minutes=15)
            inventory.commit(ctx, "order:1")
            self.assertEqual(inventory.commit(ctx, "order:1"), [])  # once
        shown = self.manage("inventory.item.show", {"id": item["id"]})["variants"][0]
        self.assertEqual((shown["on_hand"], shown["reserved"]), ("6", "2"))
        self.run_jobs_at(timezone.now() + timedelta(minutes=16))
        shown = self.manage("inventory.item.show", {"id": item["id"]})["variants"][0]
        self.assertEqual((shown["on_hand"], shown["reserved"]), ("6", "0"))
        with self.there() as ctx:
            inventory.void(ctx, "order:1")
            inventory.void(ctx, "order:1")
        self.assertEqual(self.manage("inventory.item.show", {"id": item["id"]})["variants"][0]["on_hand"], "10")

    def test_a_bundle_moves_its_parts(self):
        soda = self.tracked(opening="10")
        chips = self.tracked(title="Chips", opening="10")
        combo = self.item(title="Combo", base_price="2500", components=[
            {"variant": soda["variants"][0]["id"], "quantity": "2"}, {"variant": chips["variants"][0]["id"]}])
        self.assertEqual((combo["bundle"], combo["parts_total"]), (True, "3540.00"))
        for x in (soda, chips, combo):
            self.manage("inventory.item.publish", {"id": x["id"]})
        with self.there() as ctx:
            inventory.reserve(ctx, [{"variant": combo["variants"][0]["id"], "quantity": "3"}], "order:9")
            inventory.commit(ctx, "order:9")
        self.assertEqual(self.manage("inventory.item.show", {"id": soda["id"]})["variants"][0]["on_hand"], "4")
        self.assertEqual(self.manage("inventory.item.show", {"id": chips["id"]})["variants"][0]["on_hand"], "7")
        with self.assertRaises(Conflict):
            self.manage("inventory.variant.remove", {"id": soda["variants"][0]["id"]})

    def test_batches_leave_first_expiring_first_and_warn_before_they_expire(self):
        kibo, kibo_token = self.keeper()
        today = timezone.now().date()
        item = self.item(title="Amoxicillin", batches=True, opening="5", lot="A1",
                         expiry_date=str(today + timedelta(days=40)))
        self.assertTrue(item["tracked"])
        v = item["variants"][0]["id"]
        with self.assertRaises(Invalid):
            self.manage("inventory.stock.move", {"variant": v, "kind": "receipt", "quantity": "5"})
        self.manage("inventory.stock.move", {"variant": v, "kind": "receipt", "quantity": "5", "lot": "A0",
                                             "expiry_date": str(today + timedelta(days=10))})
        self.manage("inventory.item.publish", {"id": item["id"]})
        with self.there() as ctx:
            inventory.commit(ctx, "sale:7", [{"variant": v, "quantity": "6"}])
        batches = self.manage("inventory.stock.batches", {"id": v})["items"]
        self.assertEqual([(b["lot"], b["on_hand"]) for b in batches], [("A0", "0"), ("A1", "4")])
        self.assertEqual([b["lot"] for b in self.manage("inventory.stock.expiring", {"days": 60})["items"]], ["A1"])
        self.run_jobs_at(timezone.now() + timedelta(days=11))
        self.assertIn("Expiring: Amoxicillin", self.inbox(kibo_token))

    def test_stock_moves_between_inventories(self):
        warehouse = self.manage("inventory.inventory.create", {"name": "Warehouse"})
        shop = self.tracked(opening="10", sku="SODA")
        back = self.tracked(opening="0", sku="SODA", inventory=warehouse["id"])  # the same SKU, another inventory
        self.manage("inventory.stock.transfer", {"source": shop["variants"][0]["id"],
                                                 "target": back["variants"][0]["id"], "quantity": "4"})
        self.assertEqual(self.manage("inventory.item.show", {"id": back["id"]})["variants"][0]["on_hand"], "4")
        self.assertEqual(self.manage("inventory.item.show", {"id": shop["id"]})["variants"][0]["on_hand"], "6")

    def test_the_value_of_stock_on_hand(self):
        self.tracked(opening="10")
        value = self.manage("inventory.stock.value")["currencies"]["TZS"]
        self.assertEqual(value, {"cost": "7000.00", "price": "11800.00", "uncosted": "0"})


class Digital(Base):
    def setUp(self):
        super().setUp()
        self.asha, self.asha_token = self.person("Asha")

    def ebook(self):
        item = self.item(title="Swahili for beginners", kind="digital", base_price="5000", tracked=True)
        with self.assertRaises(Conflict) as caught:
            self.manage("inventory.item.publish", {"id": item["id"]})
        self.assertEqual(caught.exception.code, "digital_without_deliverable")
        file = self.upload("inventory.deliverable.upload", name="book.pdf", content_type="application/pdf",
                           data=b"%PDF-1.4")
        self.manage("inventory.deliverable.create", {"item": item["id"], "kind": "file", "file": file,
                                                     "label": "The book", "downloads": 2})
        item = self.manage("inventory.deliverable.create", {"item": item["id"], "kind": "keys",
                                                            "label": "Course code"})
        pool = [d for d in item["deliverables"] if d["kind"] == "keys"][0]
        out = self.manage("inventory.keys.add", {"id": pool["id"], "keys": ["K-1", "K-2", "K-1"]})
        self.assertEqual((out["added"], out["keys_left"]), (2, 2))
        self.manage("inventory.item.publish", {"id": item["id"]})
        return item

    def test_a_buyer_gets_a_file_and_a_key_once_per_sale(self):
        item = self.ebook()
        self.assertFalse(item["tracked"])
        v = item["variants"][0]["id"]
        with self.there() as ctx:
            first = inventory.deliver(ctx, v, self.asha.id, "order:1:1")
            again = inventory.deliver(ctx, v, self.asha.id, "order:1:1")
        self.assertEqual(sorted(g["kind"] for g in first), ["file", "keys"])
        self.assertEqual({g["id"] for g in first}, {g["id"] for g in again})
        self.assertIn("Ready: Swahili for beginners", self.inbox(self.asha_token))
        mine = self.call("inventory.grant.mine", token=self.asha_token)["items"]
        key = [g for g in mine if g["kind"] == "keys"][0]
        self.assertEqual(self.call("inventory.grant.open", {"id": key["id"]}, token=self.asha_token)["key"], "K-1")
        file = [g for g in mine if g["kind"] == "file"][0]
        opened = self.call("inventory.grant.open", {"id": file["id"]}, token=self.asha_token)
        self.assertEqual(opened["downloads_left"], 1)
        self.call("inventory.grant.open", {"id": file["id"]}, token=self.asha_token)
        with self.assertRaises(Conflict) as caught:
            self.call("inventory.grant.open", {"id": file["id"]}, token=self.asha_token)
        self.assertEqual(caught.exception.code, "downloads_used_up")
        boss_grants = self.call("inventory.grant.mine", token=self.boss_token)["items"]
        self.assertEqual(boss_grants, [])
        with self.assertRaises(NotFound):
            self.call("inventory.grant.open", {"id": key["id"]}, token=self.boss_token)

    def test_keys_run_out_and_a_refund_revokes_what_was_handed_over(self):
        item = self.ebook()
        v = item["variants"][0]["id"]
        with self.there() as ctx:
            inventory.deliver(ctx, v, self.asha.id, "order:1")
            inventory.deliver(ctx, v, self.asha.id, "order:2")
            with self.assertRaises(Conflict) as caught:
                inventory.deliver(ctx, v, self.asha.id, "order:3")
            self.assertEqual(caught.exception.code, "keys_run_out")
            self.assertEqual(inventory.revoke(ctx, "order:1"), 2)
        self.assertEqual(len(self.call("inventory.grant.mine", token=self.asha_token)["items"]), 2)

    def test_anyone_sees_an_active_item_without_its_cost(self):
        item = self.ebook()
        shown = self.call("inventory.public.item", {"id": item["id"]})
        self.assertNotIn("cost", shown["variants"][0])
        self.assertEqual([d["kind"] for d in shown["deliverables"]], ["file", "keys"])
        draft = self.item(title="Hidden")
        with self.assertRaises(NotFound):
            self.call("inventory.public.item", {"id": draft["id"]})
        self.assertEqual(inventory.describe(item["id"])["title"], "Swahili for beginners")

    def test_a_person_s_digital_goods_are_exported_and_erased(self):
        item = self.ebook()
        with self.there() as ctx:
            inventory.deliver(ctx, item["variants"][0]["id"], self.asha.id, "order:1")
        with system_context(self.root.id) as ctx:
            self.assertEqual(len(personal.export(ctx, self.asha.id)["grants"]), 2)
            self.assertEqual(personal.erase(ctx, self.asha.id), 2)
            self.assertEqual(personal.export(ctx, self.asha.id)["grants"], [])


class Extras(Base):
    def test_a_place_begins_from_a_starter_catalogue_once(self):
        listed = {x["code"]: x for x in self.manage("inventory.starter.list")["items"]}
        self.assertIn("pharmacy", listed)
        done = self.manage("inventory.starter.apply", {"code": "pharmacy"})
        self.assertEqual((done["fields"], done["items"], done["skipped"], done["errors"]),
                         (2, listed["pharmacy"]["items"], 0, []))
        items = self.manage("inventory.item.list")["items"]
        self.assertTrue(all(i["status"] == "draft" for i in items))
        cats = {c["name"] for c in self.manage("inventory.category.list")["items"]}
        self.assertTrue({"Medicines", "Pain relief", "First aid"} <= cats)
        again = self.manage("inventory.starter.apply", {"code": "pharmacy"})
        self.assertEqual((again["fields"], again["items"], again["skipped"]), (0, 0, listed["pharmacy"]["items"]))
        with self.assertRaises(NotFound):
            self.manage("inventory.starter.apply", {"code": "spaceport"})

    def test_a_variant_shows_its_own_picture(self):
        picture = self.upload("inventory.picture.upload")
        item = self.item(title="Cap", options=[{"name": "size", "values": ["S", "L"]}],
                         variants=[{"options": {"size": "S"}, "base_price": "5000"},
                                   {"options": {"size": "L"}, "base_price": "5000"}])
        small = item["variants"][0]
        changed = self.manage("inventory.variant.update", {"id": small["id"], "picture": picture})
        self.assertEqual(changed["variants"][0]["picture"], picture)
        with self.assertRaises(Invalid):
            self.manage("inventory.variant.update", {"id": small["id"],
                                                     "picture": "00000000-0000-0000-0000-000000000000"})
        cleared = self.manage("inventory.variant.update", {"id": small["id"], "picture": ""})
        self.assertIsNone(cleared["variants"][0]["picture"])

    def test_media_are_pictures_and_videos_each_variant_showing_its_own(self):
        red = self.upload("inventory.media.upload")
        blue = self.upload("inventory.media.upload")
        both = self.upload("inventory.media.upload")
        clip = self.upload("inventory.media.upload", name="a.mp4", content_type="video/mp4", data=b"\x00\x00")
        item = self.item(title="Shirt", options=[{"name": "colour", "values": ["Red", "Blue"]},
                                                 {"name": "size", "values": ["S", "L"]}],
                         variants=[{"options": {"colour": c, "size": z}, "base_price": "9000"}
                                   for c in ("Red", "Blue") for z in ("S", "L")],
                         media=[{"file": both, "caption": "Front"},
                                {"file": red, "match": {"Colour": "red"}},
                                {"file": blue, "match": {"colour": "Blue"}},
                                {"file": clip, "caption": "On a model"}])
        self.assertEqual([(m["kind"], m["match"]) for m in item["media"]],
                         [("image", {}), ("image", {"colour": "red"}), ("image", {"colour": "Blue"}),
                          ("video", {})])
        self.assertEqual(item["pictures"], [both, red, blue])  # pictures follow, videos left out
        shown = self.manage("inventory.item.show", {"id": item["id"]})
        self.assertTrue(all(m["url"] for m in shown["media"]))
        shown = {(v["options"]["colour"], v["options"]["size"]): v["media"] for v in item["variants"]}
        self.assertEqual(shown[("Red", "L")], [red])
        self.assertEqual(shown[("Blue", "S")], [blue])
        again = self.manage("inventory.item.update", {"id": item["id"], "pictures": [red, both]})
        self.assertEqual([(m["file"], m["match"]) for m in again["media"]],
                         [(red, {"colour": "red"}), (both, {}), (clip, {})])  # kept its match and the video
        for bad in ([{"file": both, "match": {"colour": ""}}], [{"file": "00000000-0000-0000-0000-000000000000"}],
                    [{"file": both, "match": {f"k{n}": "v" for n in range(7)}}]):
            with self.assertRaises(Invalid):
                self.manage("inventory.item.update", {"id": item["id"], "media": bad})

    def test_a_service_is_booked_by_the_slot_up_to_its_capacity(self):
        from datetime import datetime, timezone as tz
        from unittest import mock

        with self.assertRaises(Invalid):
            self.item(title="Bad", kind="service", details={"hours": [{"days": [7], "from": "09:00", "to": "10:00"}]})
        with self.assertRaises(Invalid):
            self.item(title="Bad", kind="service", details={"hours": [{"days": [0], "from": "10:00", "to": "09:00"}]})
        cut = self.item(title="Haircut", kind="service", details={
            "duration_minutes": 60, "capacity": 2, "hours": [{"days": [0], "from": "09:00", "to": "11:00"}]})
        self.manage("inventory.item.publish", {"id": cut["id"]})
        variant = cut["variants"][0]["id"]
        monday = datetime(2027, 1, 4, 5, 0, tzinfo=tz.utc)  # 08:00 in Dar es Salaam
        with mock.patch("siliconie.inventory.application.bookings.now", return_value=monday):
            found = self.call("inventory.public.slots", {"item": cut["id"], "days": 1})
            self.assertEqual(found["time_zone"], "Africa/Dar_es_Salaam")
            self.assertEqual([(x["starts_at"][11:16], x["left"]) for x in found["items"]],
                             [("09:00", "2"), ("10:00", "2")])
            nine = found["items"][0]["starts_at"]
            with self.there() as ctx:
                inventory.book(ctx, variant, nine, 1, "order:a", self.boss.id)
                inventory.book(ctx, variant, nine, 1, "order:a", self.boss.id)  # the same hold
                inventory.book(ctx, variant, nine, 1, "order:b", None)
                with self.assertRaises(Conflict) as full:
                    inventory.book(ctx, variant, nine, 1, "order:c", None)
                with self.assertRaises(Conflict) as off:
                    inventory.book(ctx, variant, "2027-01-04T09:30:00+03:00", 1, "order:d", None)
                self.assertEqual(inventory.confirm_bookings(ctx, "order:a"), 1)
            self.assertEqual((full.exception.code, off.exception.code), ("slot_full", "slot_not_offered"))
            left = self.call("inventory.public.slots", {"item": cut["id"], "days": 1})["items"]
            self.assertEqual(left[0]["left"], "0")
            booked = self.manage("inventory.booking.list", {"first": "2027-01-04"})["items"]
            self.assertEqual([(b["title"], b["status"]) for b in booked], [("Haircut", "booked")])
        later = datetime(2027, 1, 4, 5, 40, tzinfo=tz.utc)  # order:b's hold has run out
        with mock.patch("siliconie.inventory.application.bookings.now", return_value=later):
            left = self.call("inventory.public.slots", {"item": cut["id"], "days": 1})["items"]
            self.assertEqual(left[0]["left"], "1")
            with self.there() as ctx:
                self.assertEqual(inventory.release_bookings(ctx, "order:a"), 1)
            left = self.call("inventory.public.slots", {"item": cut["id"], "days": 1})["items"]
            self.assertEqual(left[0]["left"], "2")


class Licence(Base):
    def test_a_place_without_the_licence_cannot_make_items(self):
        from siliconie.kernel import NotEntitled

        self.manage("kernel.settings.set", {"key": "authority.entitlements.enforced", "value": True})
        registry.one("kernel.cache").clear()
        with self.assertRaises(NotEntitled):
            self.item()
