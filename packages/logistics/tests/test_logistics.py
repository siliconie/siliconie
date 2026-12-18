from decimal import Decimal
from uuid import UUID

from siliconie.kernel import Conflict, Forbidden, Invalid, Limited, NotFound, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.logistics.application import personal
from siliconie.logistics.domain import rules
from siliconie.logistics.interface import api as logistics
from support import LogisticsTestCase


class Layers(LayerTests):
    package = "siliconie.logistics"


class Rules(LogisticsTestCase):
    def test_a_shipment_only_moves_forward(self):
        self.assertEqual(rules.move("assigned", "picked_up"), "picked_up")
        self.assertEqual(rules.move("in_transit", "failed"), "failed")
        for status, to in (("in_transit", "picked_up"), ("assigned", "delivered"), ("unassigned", "picked_up")):
            with self.assertRaises(Exception):
                rules.move(status, to)
        self.assertTrue(rules.can_cancel("assigned"))
        self.assertFalse(rules.can_cancel("picked_up"))


class Base(LogisticsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.boss_token, self.shop = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")

    def manage(self, operation, data=None, token=None, place=None):
        return self.call(operation, data, token=token or self.boss_token, container=(place or self.shop)["id"],
                         audience="manage")

    def member_of(self, place, name):
        from siliconie.container.interface import api as containers

        p, token = self.person(name)
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(place["id"]) as ctx:
                containers.admit(ctx, place["id"], p.id)
        self.settle()
        registry.one("kernel.cache").clear()
        return p, token

    def rider(self, place=None, token=None, name="Baraka"):
        place = place or self.shop
        p, ptoken = self.member_of(place, name)
        d = self.manage("logistics.driver.create", {"person": str(p.id), "phone": "0713"}, token=token,
                        place=place)
        return d, ptoken

    def zones(self, place=None, token=None):
        self.manage("logistics.zone.create", {"name": "Arusha", "regions": ["Arusha"], "fee": "3000",
                                              "per_kg": "500", "eta_days": 1}, token=token, place=place)

    def send(self, **extra):
        data = {"destination": {"region": "Arusha", "district": "Meru", "street": "Moshi Rd"},
                "recipient_phone": "0712 000 000", "recipient_name": "Asha", "recipient": str(self.asha.id),
                "items": [{"title": "Soda", "quantity": "2"}], "weight_grams": 1500, "value": "2000",
                "currency": "TZS", **extra}
        return self.manage("logistics.shipment.send", data)

    def inbox(self, token):
        return [n["title"] for n in self.call("notifications.inbox.list", token=token)["items"]]


class OwnRiders(Base):
    def test_a_shop_delivers_with_its_own_rider_who_needs_the_recipient_s_code(self):
        self.zones()
        rider, rider_token = self.rider()
        sent = self.send()
        self.assertEqual((sent["status"], sent["carrier"], sent["fee"]), ("unassigned", self.shop["id"], "4000.00"))
        code = sent["delivery_code"]
        parcel = self.call("logistics.parcel.mine", token=self.asha_token)["items"][0]
        self.assertEqual(parcel["delivery_code"], code)
        self.manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        self.assertIn(f"New delivery for you: {sent['tracking_code']}", self.inbox(rider_token))
        mine = self.call("logistics.delivery.mine", token=rider_token)["items"]
        self.assertEqual([s["id"] for s in mine], [sent["id"]])
        self.assertNotIn("delivery_code", mine[0])
        with self.assertRaises(NotFound):
            self.call("logistics.delivery.record", {"id": sent["id"], "status": "picked_up"},
                      token=self.asha_token)
        with self.assertRaises(Conflict):
            self.call("logistics.delivery.record", {"id": sent["id"], "status": "delivered", "code": code,
                                                    "received_by": "Asha"}, token=rider_token)
        self.call("logistics.delivery.record", {"id": sent["id"], "status": "picked_up"}, token=rider_token)
        self.assertIn(f"Your delivery {sent['tracking_code']} was picked up", self.inbox(self.asha_token))
        with self.assertRaises(Conflict):
            self.manage("logistics.shipment.cancel", {"id": sent["id"], "reason": "Too late"})
        with self.assertRaises(Conflict) as caught:
            self.call("logistics.delivery.record", {"id": sent["id"], "status": "delivered", "code": "9999x",
                                                    "received_by": "Asha"}, token=rider_token)
        self.assertEqual(caught.exception.code, "wrong_delivery_code")
        with self.assertRaises(Invalid):
            self.call("logistics.delivery.record", {"id": sent["id"], "status": "delivered", "code": code},
                      token=rider_token)
        done = self.call("logistics.delivery.record", {"id": sent["id"], "status": "delivered", "code": code,
                                                       "received_by": "Asha", "lat": -3.37, "lng": 36.68},
                         token=rider_token)
        self.assertEqual((done["status"], done["proof"]["received_by"]), ("delivered", "Asha"))
        from siliconie.documents.interface import api as documents

        pod = documents.about(None, "logistics.shipment", sent["id"])
        self.assertEqual([(d["number"], d["data"]["received_by"]) for d in pod], [(done["proof"]["number"], "Asha")])
        self.assertTrue(done["proof"]["number"].startswith("POD-"))
        self.assertEqual([x["status"] for x in done["steps"]], ["unassigned", "assigned", "picked_up", "delivered"])
        self.assertEqual(self.call("logistics.delivery.mine", token=rider_token)["items"], [])

    def test_a_parcel_asks_for_the_carrier_s_extras_and_pays_only_for_those(self):
        zone = self.manage("logistics.zone.create", {
            "name": "Arusha", "regions": ["Arusha"], "fee": "3000", "per_kg": "500", "eta_days": 1,
            "surcharges": [{"label": "Fragile", "amount": "1500", "optional": True},
                           {"label": "Fuel", "amount": "200"}]})
        self.assertEqual([x["label"] for x in zone["surcharges"]], ["Fragile", "Fuel"])
        plain = self.send()
        self.assertEqual((plain["fee"], plain["extras"]), ("4200.00", []))  # 3000 + 2 kg x 500 + fuel
        careful = self.send(extras=["fragile"])
        self.assertEqual((careful["fee"], careful["extras"]), ("5700.00", ["Fragile"]))
        with self.assertRaises(Invalid) as caught:
            self.send(extras=["Helicopter"])
        self.assertEqual(caught.exception.fields, {"extras": "extra_not_offered"})
        with self.assertRaises(Invalid):
            self.manage("logistics.zone.update", {"id": zone["id"], "surcharges": [{"label": "Bad"}]})

    def test_the_rider_says_where_it_is_and_the_recipient_and_shop_see_it(self):
        self.zones()
        rider, rider_token = self.rider()
        sent = self.send()
        stranger = self.person("Stranger")[1]
        here = {"subject_type": "logistics.shipment", "subject_id": str(sent["id"])}

        def report(token, lat=-3.37, lng=36.68):
            return self.call("tracking.position.report", {**here, "lat": lat, "lng": lng}, token=token,
                             container=self.shop["id"])

        self.manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        self.call("logistics.delivery.record", {"id": sent["id"], "status": "picked_up"}, token=rider_token)
        self.assertEqual(report(rider_token)["lat"], -3.37)
        for token in (self.asha_token, stranger):  # following is not carrying
            with self.assertRaises(NotFound):
                report(token)
        seen = self.call("tracking.position.show", here, token=self.asha_token, container=self.shop["id"])
        self.assertEqual((seen["latest"]["lat"], seen["latest"]["lng"]), (-3.37, 36.68))
        with self.assertRaises(NotFound):
            self.call("tracking.position.show", here, token=stranger, container=self.shop["id"])
        shown = self.manage("logistics.shipment.show", {"id": sent["id"]})
        self.assertEqual(shown["position"]["lng"], 36.68)
        self.assertEqual([x["status"] for x in shown["steps"]], ["unassigned", "assigned", "picked_up"])
        self.assertNotIn("36.68", str(self.call("logistics.track", {"code": sent["tracking_code"]})))
        self.call("logistics.delivery.record", {"id": sent["id"], "status": "delivered",
                                                "code": sent["delivery_code"], "received_by": "Asha"},
                  token=rider_token)
        with self.assertRaises(Conflict):  # delivered: no longer moving
            report(rider_token)
        self.assertIsNone(self.manage("logistics.shipment.show", {"id": sent["id"]})["position"])

    def test_a_rider_shares_where_they_are_once_for_all_they_carry_and_dispatch_sees_them_on_a_map(self):
        self.zones()
        rider, rider_token = self.rider()
        idle, idle_token = self.rider(name="Idle")
        first, second = self.send(), self.send()
        self.assertEqual(self.call("logistics.delivery.here", {"lat": -6.8, "lng": 39.28}, token=rider_token),
                         {"shipments": 0})  # carrying nothing yet
        for sent in (first, second):
            self.manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        waiting = self.manage("logistics.rider.where")["items"]
        self.assertEqual([(str(x["driver"]), x["carrying"], x["position"]) for x in waiting],
                         [(str(rider["id"]), 2, None)])  # the idle rider carries nothing: not listed
        self.assertEqual(self.call("logistics.delivery.here", {"lat": -6.8, "lng": 39.28, "accuracy_m": 12},
                                   token=rider_token), {"shipments": 2})
        seen = self.manage("logistics.rider.where")["items"][0]
        self.assertEqual((seen["name"], seen["position"]["lat"], seen["position"]["lng"]), ("Baraka", -6.8, 39.28))
        here = {"subject_type": "logistics.shipment", "subject_id": str(second["id"])}
        self.assertEqual(self.call("tracking.position.show", here, token=self.asha_token,
                                   container=self.shop["id"])["latest"]["lat"], -6.8)
        self.assertEqual(self.call("logistics.delivery.here", {"lat": -6.8, "lng": 39.28}, token=idle_token),
                         {"shipments": 0})
        with self.assertRaises(Forbidden):  # only a place's dispatchers see its riders
            self.manage("logistics.rider.where", token=rider_token)
        with self.assertRaises(Invalid):
            self.call("logistics.delivery.here", {"lat": 95, "lng": 39.28}, token=rider_token)

    def test_someone_given_both_codes_adds_a_parcel_sent_by_hand_to_their_parcels(self):
        self.zones()
        sent = self.send(recipient=None)
        mine = lambda token: [str(p["id"]) for p in self.call("logistics.parcel.mine", token=token)["items"]]  # noqa
        self.assertEqual(mine(self.asha_token), [])
        add = lambda token, door: self.call("logistics.parcel.add", {  # noqa: E731
            "tracking_code": sent["tracking_code"].lower(), "delivery_code": door}, token=token)
        for wrong in ("0000", ""):
            with self.assertRaises(NotFound):
                add(self.asha_token, wrong)
        added = add(self.asha_token, sent["delivery_code"])
        self.assertEqual((str(added["id"]), added["delivery_code"]), (str(sent["id"]), sent["delivery_code"]))
        self.assertEqual(mine(self.asha_token), [str(sent["id"])])
        add(self.asha_token, sent["delivery_code"])  # again: still theirs
        other = self.person("Juma")[1]
        with self.assertRaises(NotFound):  # already someone's: not another's to take
            add(other, sent["delivery_code"])
        self.assertEqual(mine(other), [])

    def test_a_parcels_door_code_cannot_be_guessed(self):
        self.zones()
        sent = self.send(recipient=None)
        add = lambda token, door: self.call("logistics.parcel.add", {  # noqa: E731
            "tracking_code": sent["tracking_code"], "delivery_code": door}, token=token)
        wrong = next(c for c in ("0000", "0001") if c != sent["delivery_code"])
        juma = self.person("Juma")[1]
        for token in [self.asha_token] * 5 + [juma] * 5:  # ten wrong tries, by two people
            with self.assertRaises(NotFound):
                add(token, wrong)
        with self.assertRaises(Limited):  # the parcel takes no more tries for now, even the right code
            add(self.asha_token, sent["delivery_code"])
        self.assertEqual(self.call("logistics.parcel.mine", token=self.asha_token)["items"], [])

    def test_anyone_tracks_by_code_without_names_phones_or_streets(self):
        self.zones()
        sent = self.send()
        shown = self.call("logistics.track", {"code": sent["tracking_code"].lower()})
        self.assertEqual((shown["status"], shown["to"]), ("unassigned", {"region": "Arusha", "district": "Meru"}))
        self.assertNotIn("Moshi", str(shown))
        self.assertNotIn("0712", str(shown))
        with self.assertRaises(NotFound):
            self.call("logistics.track", {"code": "NOPE"})

    def test_a_round_of_shipments_is_one_trip_whose_stops_follow_the_shipments(self):
        from siliconie.routing.interface import api as routing

        self.zones()
        rider, rider_token = self.rider()
        first, second = self.send(), self.send()
        trip = self.manage("logistics.trip.plan", {"driver": rider["id"], "shipments": [first["id"], second["id"]],
                                                   "name": "Morning"})
        self.assertEqual([s["kind"] for s in trip["stops"]], ["dropoff", "dropoff"])  # the shop gave no address
        self.assertEqual({str(s["id"]) for s in self.call("logistics.delivery.mine", token=rider_token)["items"]},
                         {str(first["id"]), str(second["id"])})
        self.assertEqual([t["name"] for t in self.call("routing.trip.mine", token=rider_token)], ["Morning"])
        for sent in (first, second):
            self.call("logistics.delivery.record", {"id": sent["id"], "status": "picked_up"}, token=rider_token)
        self.call("logistics.delivery.record", {"id": first["id"], "status": "delivered",
                                                "code": first["delivery_code"], "received_by": "Asha"},
                  token=rider_token)
        self.assertEqual(routing.trip(trip["id"])["status"], "started")
        self.call("logistics.delivery.record", {"id": second["id"], "status": "failed", "note": "Nobody home"},
                  token=rider_token)
        done = routing.trip(trip["id"])
        self.assertEqual((done["status"], [s["status"] for s in done["stops"]]), ("finished", ["done", "skipped"]))
        with self.assertRaises(Invalid):
            self.manage("logistics.trip.plan", {"driver": rider["id"], "shipments": []})

    def test_a_shop_that_says_where_it_sends_from_gets_a_pickup_stop(self):
        self.zones()
        rider, _ = self.rider()
        with self.assertRaises(Invalid):
            self.manage("kernel.settings.set", {"key": "logistics.send_from", "value": {"notes": "back door"}})
        self.manage("kernel.settings.set", {"key": "logistics.send_from", "value": {
            "region": "Dar es Salaam", "district": "Ilala", "street": "Uhuru St", "lat": -6.816, "lng": 39.28}})
        sent = self.send()
        self.assertEqual((sent["origin"]["street"], sent["origin"]["lat"]), ("Uhuru St", -6.816))
        self.assertTrue(sent["origin"]["label"])  # the shop's name
        trip = self.manage("logistics.trip.plan", {"driver": rider["id"], "shipments": [sent["id"]]})
        self.assertEqual([s["kind"] for s in trip["stops"]], ["pickup", "dropoff"])
        self.assertGreater(trip["distance_km"], 400)  # Dar to Arusha, roughly

    def test_zones_drivers_and_vehicles_are_kept_by_pricing_roster_and_assets(self):
        from siliconie.assets.interface import api as assets
        from siliconie.pricing.interface import api as pricing
        from siliconie.roster.interface import api as roster

        self.zones()
        rider, _ = self.rider()
        boat = self.manage("logistics.vehicle.create", {"mode": "inland_water", "plate": "MV 1"})
        place = self.shop["id"]
        self.assertEqual([(r["name"], r["base"]) for r in pricing.of_place(place, "logistics.delivery")],
                         [("Arusha", "3000.00")])
        self.assertEqual(roster.member(rider["id"])["skills"], ["driver", "motorcycle"])
        shown = assets.asset(boat["id"])
        self.assertEqual((shown["kind"], shown["name"]), ("assets.vessel", "MV 1"))
        self.manage("logistics.vehicle.update", {"id": boat["id"], "active": False})
        self.assertEqual(assets.asset(boat["id"])["status"], "retired")
        self.manage("logistics.driver.update", {"id": rider["id"], "mode": "bicycle", "active": False})
        self.assertEqual((roster.member(rider["id"])["skills"], roster.member(rider["id"])["active"]),
                         (["bicycle", "driver"], False))

    def test_a_driver_must_be_a_member_and_a_failed_delivery_says_why(self):
        self.zones()
        outsider, _ = self.person("Outsider")
        with self.assertRaises(Conflict) as caught:
            self.manage("logistics.driver.create", {"person": str(outsider.id)})
        self.assertEqual(caught.exception.code, "driver_not_a_member")
        rider, rider_token = self.rider()
        sent = self.send()
        self.manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        self.manage("logistics.shipment.record", {"id": sent["id"], "status": "picked_up"})
        with self.assertRaises(Invalid):
            self.call("logistics.delivery.record", {"id": sent["id"], "status": "failed"}, token=rider_token)
        self.call("logistics.delivery.record", {"id": sent["id"], "status": "failed", "note": "Nobody home"},
                  token=rider_token)
        self.assertIn(f"Your delivery {sent['tracking_code']} could not be made", self.inbox(self.asha_token))
        again = self.manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        self.assertEqual(again["status"], "assigned")

    def test_a_shipment_is_cancelled_before_pickup(self):
        self.zones()
        sent = self.send()
        with self.assertRaises(Invalid):
            self.manage("logistics.shipment.cancel", {"id": sent["id"], "reason": ""})
        out = self.manage("logistics.shipment.cancel", {"id": sent["id"], "reason": "Wrong address"})
        self.assertEqual(out["status"], "cancelled")


class Carriers(Base):
    def setUp(self):
        super().setUp()
        self.fleet_boss, self.fleet_token, self.fleet = self.owner("Fleet")
        self.manage("logistics.carrier.update", {"name": "Fleet Express", "modes": ["motorcycle", "road"],
                                                 "public": True}, token=self.fleet_token, place=self.fleet)
        self.zones(place=self.fleet, token=self.fleet_token)

    def fleet_manage(self, operation, data=None):
        return self.manage(operation, data, token=self.fleet_token, place=self.fleet)

    def test_a_shop_s_chosen_carrier_quotes_accepts_and_assigns(self):
        self.assertIsNone(logistics.quote(self.shop["id"], {"region": "Arusha"}))
        self.manage("kernel.settings.set", {"key": "logistics.carrier", "value": self.fleet["id"]})
        quoted = logistics.quote(self.shop["id"], {"region": "Arusha"}, 500, Decimal("1000"), "TZS")
        self.assertEqual((quoted["fee"], quoted["eta_days"]), (Decimal("3500.00"), 1))
        self.assertIsNone(logistics.quote(self.shop["id"], {"region": "Mwanza"}))
        listed = self.call("logistics.carriers")["items"]
        self.assertEqual([(c["name"], c["regions"]) for c in listed], [("Fleet Express", ["Arusha"])])

        sent = self.send()
        self.assertEqual((sent["status"], sent["offered_to"], sent["carrier"]), ("offered", self.fleet["id"], None))
        self.assertIn(f"A delivery to take: {sent['tracking_code']}", self.inbox(self.fleet_token))
        offered = self.fleet_manage("logistics.shipment.offered")["items"]
        self.assertEqual([s["id"] for s in offered], [sent["id"]])
        self.fleet_manage("logistics.shipment.accept", {"id": sent["id"]})
        rider, rider_token = self.rider(place=self.fleet, token=self.fleet_token)
        with self.assertRaises(NotFound):
            self.manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        self.fleet_manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        carried = self.fleet_manage("logistics.shipment.carried", {"status": "assigned"})["items"]
        self.assertEqual([s["id"] for s in carried], [sent["id"]])
        shown = self.manage("logistics.shipment.show", {"id": sent["id"]})
        self.assertEqual(shown["carrier"], self.fleet["id"])
        self.assertEqual(self.call("logistics.track", {"code": sent["tracking_code"]})["carrier"], "Fleet Express")

    def test_cash_on_delivery_fees_and_claims_are_what_the_carrier_and_shop_owe_each_other(self):
        from siliconie.settlement.interface import api as settlement

        sent = self.send(carrier=self.fleet["id"], collect="25000", fee="3000", value="40000", currency="TZS")
        self.fleet_manage("logistics.shipment.accept", {"id": sent["id"]})
        rider, rider_token = self.rider(place=self.fleet, token=self.fleet_token)
        self.fleet_manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        self.call("logistics.delivery.record", {"id": sent["id"], "status": "picked_up"}, token=rider_token)
        delivered = {"id": sent["id"], "status": "delivered", "code": sent["delivery_code"], "received_by": "Asha"}
        with self.assertRaises(Invalid) as caught:  # the cash must be taken
            self.call("logistics.delivery.record", delivered, token=rider_token)
        self.assertEqual(caught.exception.fields, {"collected": "required"})
        self.call("logistics.delivery.record", {**delivered, "collected": True}, token=rider_token)
        owed = settlement.balances(UUID(str(self.fleet["id"])))
        self.assertEqual([(str(b["place"]), b["owed"]) for b in owed], [(str(self.shop["id"]), Decimal("22000.00"))])

        claim = {"subject_type": "logistics.shipment", "subject_id": str(sent["id"]), "kind": "damaged",
                 "description": "The screen was cracked"}
        with self.assertRaises(Invalid):  # more than the goods were worth
            self.manage("claims.claim.file", {**claim, "amount": "50000"})
        filed = self.manage("claims.claim.file", {**claim, "amount": "10000"})
        self.assertEqual((filed["against"], filed["subject_label"]), (self.fleet["id"], sent["tracking_code"]))
        self.fleet_manage("claims.claim.decide", {"id": filed["id"], "approve": True, "amount": "8000"})
        owed = settlement.balances(UUID(str(self.fleet["id"])))
        self.assertEqual(owed[0]["owed"], Decimal("30000.00"))
        paid = self.fleet_manage("settlement.payout.create", {"other": self.shop["id"], "currency": "TZS",
                                                              "method": "cash", "reference": "Handed over"})
        self.assertEqual((paid["amount"], paid["status"]), ("30000.00", "paid"))

    def test_a_declined_shipment_goes_to_the_pool_and_the_first_claim_wins(self):
        sent = self.send(carrier=self.fleet["id"])
        self.fleet_manage("logistics.shipment.decline", {"id": sent["id"], "reason": "Too far"})
        pool = self.fleet_manage("logistics.shipment.pool")["items"]
        self.assertEqual([s["id"] for s in pool], [sent["id"]])
        other_boss, other_token, other = self.owner("Other")
        with self.assertRaises(Forbidden):
            self.manage("logistics.shipment.claim", {"id": sent["id"]}, token=other_token, place=other)
        self.manage("logistics.carrier.update", {"public": True}, token=other_token, place=other)
        self.manage("logistics.shipment.claim", {"id": sent["id"]}, token=other_token, place=other)
        with self.assertRaises(Conflict) as caught:
            self.fleet_manage("logistics.shipment.claim", {"id": sent["id"]})
        self.assertEqual(caught.exception.code, "shipment_taken")
        self.assertEqual(self.fleet_manage("logistics.shipment.pool")["items"], [])

    def test_only_listed_carriers_are_offered_shipments(self):
        other_boss, other_token, other = self.owner("Hidden")
        self.manage("logistics.carrier.update", {"name": "Hidden"}, token=other_token, place=other)
        with self.assertRaises(NotFound):
            self.send(carrier=other["id"])
        sent = self.send(carrier="pool")
        self.assertEqual((sent["status"], sent["carrier"]), ("unassigned", None))
        moved = self.manage("logistics.shipment.offer", {"id": sent["id"], "carrier": self.fleet["id"]})
        self.assertEqual(moved["offered_to"], self.fleet["id"])

    def test_zones_need_regions_and_modes_are_known(self):
        with self.assertRaises(Invalid):
            self.fleet_manage("logistics.zone.create", {"name": "Nowhere", "regions": []})
        with self.assertRaises(Invalid):
            self.fleet_manage("logistics.vehicle.create", {"mode": "rocket"})
        v = self.fleet_manage("logistics.vehicle.create", {"mode": "motorcycle", "plate": "MC 123 ABC"})
        shown = self.fleet_manage("logistics.carrier.show")
        self.assertEqual(([z["name"] for z in shown["zones"]], shown["vehicles"][0]["id"]), (["Arusha"], v["id"]))


class Orders(Base):
    """A paid order delivered through commerce, end to end."""

    def item(self):
        made = self.manage("inventory.item.create", {"title": "Soda 500ml", "base_price": "1000", "tracked": True,
                                                     "opening": "10", "details": {"weight_grams": 600}})
        return self.manage("inventory.item.publish", {"id": made["id"]})

    def test_an_order_is_quoted_shipped_and_delivered_with_the_buyer_s_pickup_code(self):
        self.zones()
        rider, rider_token = self.rider()
        soda = self.item()
        self.call("commerce.cart.add", {"variant": soda["variants"][0]["id"], "quantity": "2"},
                  token=self.asha_token)
        quote = self.call("commerce.delivery.quote", {"place": self.shop["id"], "address": {"region": "Arusha"}},
                          token=self.asha_token)
        self.assertEqual(quote["fee"], "4000.00")  # 1.2 kg begins two kilograms: 3,000 + 2 x 500
        order = self.call("commerce.checkout", {"key": "o1", "deliveries": {self.shop["id"]: {
            "method": "delivery", "address": {"region": "Arusha", "district": "Meru", "street": "Moshi Rd"},
            "phone": "0712 000 000"}}}, token=self.asha_token)["orders"][0]
        self.manage("billing.payment.record", {"invoice": order["invoice"], "method": "cash",
                                               "amount": order["total"]})
        shown = self.call("commerce.order.show", {"id": order["id"]}, token=self.asha_token)
        self.assertEqual(shown["lines"][0]["status"], "in_progress")
        sent = self.manage("logistics.shipment.sent")["items"][0]
        self.assertEqual((sent["tracking_code"], sent["reference"]), (shown["tracking_code"], order["number"]))
        self.manage("logistics.shipment.assign", {"id": sent["id"], "driver": rider["id"]})
        for status in ("picked_up", "in_transit"):
            self.call("logistics.delivery.record", {"id": sent["id"], "status": status}, token=rider_token)
        self.call("logistics.delivery.record", {"id": sent["id"], "status": "delivered",
                                                "code": shown["pickup_code"], "received_by": "Asha"},
                  token=rider_token)
        done = self.call("commerce.order.show", {"id": order["id"]}, token=self.asha_token)
        self.assertEqual((done["status"], done["lines"][0]["status"]), ("fulfilled", "completed"))

    def test_cancelling_a_paid_order_calls_its_shipment_off(self):
        self.zones()
        soda = self.item()
        self.call("commerce.cart.add", {"variant": soda["variants"][0]["id"]}, token=self.asha_token)
        order = self.call("commerce.checkout", {"key": "o2", "deliveries": {self.shop["id"]: {
            "method": "delivery", "address": {"region": "Arusha"}, "phone": "0712"}}},
            token=self.asha_token)["orders"][0]
        self.manage("billing.payment.record", {"invoice": order["invoice"], "method": "cash",
                                               "amount": order["total"]})
        self.manage("commerce.order.call_off", {"id": order["id"], "reason": "Sold out"})
        sent = self.manage("logistics.shipment.sent")["items"][0]
        self.assertEqual(sent["status"], "cancelled")


class Personal(Base):
    def test_a_recipient_s_details_are_exported_and_forgotten(self):
        self.zones()
        sent = self.send()
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.asha.id)["deliveries"][0]["recipient_phone"], "0712 000 000")
            personal.erase(ctx, self.asha.id)
        shown = self.manage("logistics.shipment.show", {"id": sent["id"]})
        self.assertEqual((shown["recipient_phone"], shown["destination"]), ("", {"region": "Arusha",
                                                                                  "district": "Meru"}))
