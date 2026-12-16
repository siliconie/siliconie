from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.geo.domain import addresses, areas
from siliconie.geo.domain.entities import MAX_SAVED
from siliconie.geo.domain.errors import Rejected
from siliconie.geo.interface import api as geo
from siliconie.geo.interface.member import KEEP
from siliconie.geo.application import personal

DAR = (-6.7924, 39.2083)
ARUSHA = (-3.3869, 36.6830)


class Layers(LayerTests):
    package = "siliconie.geo"


class Attacks(AttackTests):
    packages = ["geo"]


class Addresses(SimpleTestCase):
    def test_an_address_is_tidied_and_its_point_checked(self):
        found = addresses.clean({"region": "  Dar es  Salaam ", "street": "Morogoro Rd", "lat": "-6.8", "lng": 39.2,
                                 "colour": "blue"})
        self.assertEqual(found, {"region": "Dar es Salaam", "street": "Morogoro Rd", "lat": -6.8, "lng": 39.2})

    def test_wrong_addresses_are_refused_naming_the_field(self):
        for value, field, code in (
                (None, "to", "required"), ("Dar", "to", "invalid"), ({"notes": "by the tree"}, "to.region", "required"),
                ({"region": "Dar", "lat": 91, "lng": 0}, "to.lat", "invalid"),
                ({"region": "Dar", "lat": float("nan"), "lng": 0}, "to.lat", "invalid"),
                ({"region": "Dar", "lat": True, "lng": 0}, "to.lat", "invalid"),
                ({"region": "Dar", "lat": 1}, "to.lng", "required"), ({"region": "x" * 201}, "to.region", "too_long")):
            with self.assertRaises(Rejected) as caught:
                addresses.clean(value, "to")
            self.assertEqual((caught.exception.field, caught.exception.code), (field, code), value)
        self.assertEqual(addresses.clean(None, required=False), {})

    def test_the_public_part_has_no_street_notes_or_point(self):
        found = {"label": "Home", "country": "TZ", "region": "Arusha", "district": "Arusha City", "street": "Sokoine",
                 "notes": "blue gate", "lat": ARUSHA[0], "lng": ARUSHA[1]}
        self.assertEqual(geo.public(found), {"country": "TZ", "region": "Arusha", "district": "Arusha City"})

    def test_the_api_raises_the_kernels_invalid(self):
        with self.assertRaises(Invalid) as caught:
            geo.address({}, "destination")
        self.assertEqual(caught.exception.fields, {"destination": "required"})


class Distance(SimpleTestCase):
    def test_distance_and_box(self):
        self.assertAlmostEqual(geo.distance_km(DAR, ARUSHA), 471, delta=2)  # in a straight line
        self.assertEqual(geo.distance_km(DAR, DAR), 0)
        south, north, west, east = geo.box(DAR, 10)
        self.assertTrue(south < DAR[0] < north and west < DAR[1] < east)
        self.assertAlmostEqual(north - south, 20 / 111, places=3)


class Areas(SimpleTestCase):
    def test_an_address_with_no_point_has_a_rough_one_from_its_district_or_region(self):
        self.assertEqual(geo.where({"region": "Dar", "lat": -6.7, "lng": 39.1}), ((-6.7, 39.1), True))
        temeke, exact = geo.where({"region": "Dar es Salaam Region", "district": "Temeke Municipal"})
        self.assertFalse(exact)
        self.assertLess(geo.distance_km(temeke, DAR), 20)
        self.assertEqual(geo.rough_point({"region": "mkoa wa Arusha"}), geo.rough_point({"region": "Arusha"}))
        # a district far from the region given is not trusted: the region wins
        self.assertEqual(geo.rough_point({"region": "Mwanza", "district": "Temeke"}),
                         geo.rough_point({"region": "Mwanza"}))
        self.assertEqual(geo.where({"region": "Atlantis", "street": "Main St"}), (None, False))
        self.assertIsNone(geo.rough_point({}))

    def test_how_closely_an_area_fits(self):
        home = {"region": "dar es salaam", "district": "Kinondoni", "lat": DAR[0], "lng": DAR[1]}
        region = geo.area({"regions": ["Dar es Salaam"]})
        district = geo.area({"regions": ["Dar es Salaam"], "districts": ["Kinondoni", "Ilala"]})
        other = geo.area({"regions": ["Dar es Salaam"], "districts": ["Temeke"]})
        circle = geo.area({"centre": {"lat": DAR[0] + 0.05, "lng": DAR[1]}, "radius_km": 10})
        far = geo.area({"centre": {"lat": ARUSHA[0], "lng": ARUSHA[1]}, "radius_km": 10})
        self.assertEqual([geo.covers(a, home) for a in (region, district, other, circle, far)],
                         [geo.REGION, geo.DISTRICT, geo.NONE, geo.CIRCLE, geo.NONE])
        self.assertEqual(geo.covers(circle, {"region": "Dar es Salaam"}), geo.NONE)  # no point, no circle
        self.assertEqual(geo.covers(region, {"district": "Kinondoni"}), geo.NONE)

    def test_wrong_areas_are_refused(self):
        for value, field in (("Dar", "area"), ({}, "area.regions"), ({"regions": "Dar"}, "area.regions"),
                             ({"radius_km": 5}, "area.centre"), ({"centre": {"lat": 1, "lng": 1}}, "area.radius_km"),
                             ({"centre": {"lat": 1, "lng": 1}, "radius_km": 0}, "area.radius_km"),
                             ({"centre": {"lat": 1}, "radius_km": 2}, "area.centre.lng")):
            with self.assertRaises(Rejected) as caught:
                areas.clean(value)
            self.assertEqual(caught.exception.field, field, value)


class AddressBook(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.token, self.me = self.auth.issue()
        self.grants.grant(self.me, KEEP, self.place)

    def run_op(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.token, container=self.place).data

    def test_saving_listing_changing_and_forgetting(self):
        home = self.run_op("geo.address.add", {"label": "Home", "address": {"region": "Dar es Salaam",
                                                                            "street": "Mwenge"}})
        self.assertTrue(home["default"])
        work = self.run_op("geo.address.add", {"label": "Work", "address": {"region": "Dar es Salaam"}})
        self.assertFalse(work["default"])
        self.run_op("geo.address.update", {"id": str(work["id"]), "default": True})
        listed = self.run_op("geo.address.list")
        self.assertEqual([(a["label"], a["default"]) for a in listed], [("Work", True), ("Home", False)])
        self.assertEqual(geo.saved(self.me.id, home["id"])["street"], "Mwenge")
        self.run_op("geo.address.remove", {"id": str(work["id"])})
        self.assertEqual([(a["label"], a["default"]) for a in self.run_op("geo.address.list")], [("Home", True)])
        with self.assertRaises(Invalid):
            self.run_op("geo.address.update", {"id": str(home["id"]), "address": {"notes": "nowhere"}})

    def test_someone_elses_addresses_cannot_be_reached(self):
        home = self.run_op("geo.address.add", {"label": "Home", "address": {"region": "Arusha"}})
        token, other = self.auth.issue()
        self.grants.grant(other, KEEP, self.place)
        self.assertEqual(self.run_op("geo.address.list", token=token), [])
        for op, data in (("geo.address.update", {"id": str(home["id"]), "label": "Mine"}),
                         ("geo.address.remove", {"id": str(home["id"])})):
            with self.assertRaises(NotFound):
                self.run_op(op, data, token=token)
        self.assertIsNone(geo.saved(other.id, home["id"]))

    def test_the_book_has_a_limit_and_personal_data_can_be_taken_away(self):
        for i in range(MAX_SAVED):
            self.run_op("geo.address.add", {"label": f"#{i}", "address": {"region": "Mwanza"}})
        with self.assertRaises(Conflict):
            self.run_op("geo.address.add", {"label": "one more", "address": {"region": "Mwanza"}})
        self.assertEqual(len(personal.export(None, self.me.id)["addresses"]), MAX_SAVED)
        self.assertEqual(personal.erase(None, self.me.id), MAX_SAVED)
        self.assertEqual(self.run_op("geo.address.list"), [])
