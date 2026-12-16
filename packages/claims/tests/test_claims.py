from contextlib import ExitStack
from decimal import Decimal

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, TypeSpec, registry, types
from siliconie.kernel.models import OutboxEvent
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.claims.interface import api as claims
from siliconie.claims.interface.manage import DECIDE, FILE, READ
from siliconie.storage.models import File

PARCEL = "parcel"


class Parcels(claims.Subject):
    """Parcels in memory: the carrier answers; the shop's staff claim for the shop, the recipient for themself."""

    type = PARCEL

    def __init__(self):
        self.parcels = {}

    def against(self, subject_id):
        found = self.parcels.get(subject_id)
        return found["carrier"] if found else None

    def claimant(self, ctx, subject_id):
        found = self.parcels[subject_id]
        if ctx.container.id == found["shop"]:
            return "place"
        return "person" if ctx.actor.id == found["recipient"] else None

    def label(self, subject_id):
        return f"PARCEL-{subject_id}"

    def worth(self, subject_id):
        return Decimal("50000"), "TZS"


class Layers(LayerTests):
    package = "siliconie.claims"


class Attacks(AttackTests):
    packages = ["claims"]


class Claims(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.parcels = Parcels()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec(PARCEL), implements={PARCEL: ["claims.subject"]}))
        stack.enter_context(registry.use("claims.subject", self.parcels))
        self.addCleanup(stack.close)
        self.carrier, self.shop, self.home = self.directory.add(), self.directory.add(), self.directory.add()
        self.boss_token, self.boss = self.auth.issue()  # runs both the shop and the carrier
        for place in (self.carrier, self.shop):
            for p in (READ, DECIDE, FILE):
                self.grants.grant(self.boss, p, place)
        self.asha_token, self.asha = self.auth.issue()  # the recipient
        self.grants.grant(self.asha, FILE, self.home)
        self.parcels.parcels["p-1"] = {"carrier": self.carrier.id, "shop": self.shop.id, "recipient": self.asha.id}

    def op(self, operation, data=None, place=None, token=None):
        return self.call(operation, data, token=token or self.boss_token, container=place or self.carrier).data

    def claim(self, place=None, token=None, **given):
        return self.op("claims.claim.file", {"subject_type": PARCEL, "subject_id": "p-1", "kind": "damaged",
                                             "amount": "20000", "description": "The box was crushed", **given},
                       place=place or self.shop, token=token)

    def picture(self, person, purpose="claims.evidence"):
        f = File.objects.create(container_id=self.carrier.id, name="box.jpg", content_type="image/jpeg", size=3,
                                provider="memory", key=f"k-{File.objects.count()}", status="ready", purpose=purpose,
                                created_by=person, created_at=timezone.now())
        return str(f.id)

    def test_a_shop_claims_from_its_carrier_who_approves_less(self):
        filed = self.claim(files=[self.picture(self.boss.id)])
        self.assertEqual((filed["against"], filed["for_place"], filed["status"]),
                         (str(self.carrier.id), str(self.shop.id), "open"))
        with self.assertRaises(Conflict):  # one open claim per thing
            self.claim()
        self.assertEqual([c["id"] for c in self.op("claims.claim.list", {"status": "open"})["items"]], [filed["id"]])
        self.assertEqual([c["id"] for c in self.op("claims.claim.filed", place=self.shop)["items"]], [filed["id"]])
        listed = self.op("claims.claim.filed", place=self.shop)["items"][0]  # each place named beside its id
        self.assertEqual((listed["against_name"], listed["for_place_name"]), ("", ""))  # these places have no row
        with self.assertRaises(Invalid):
            self.op("claims.claim.decide", {"id": str(filed["id"]), "approve": True, "amount": "30000"})
        decided = self.op("claims.claim.decide", {"id": str(filed["id"]), "approve": True, "amount": "15000"})
        self.assertEqual((decided["status"], decided["approved_amount"]), ("approved", "15000.00"))
        told = OutboxEvent.objects.filter(name="claims.claim.decided").last()
        self.assertEqual((told.payload["approved"], told.payload["amount"]), (True, "15000.00"))
        with self.assertRaises(Conflict):
            self.op("claims.claim.decide", {"id": str(filed["id"]), "approve": False, "decision": "No"})
        self.assertEqual([c["status"] for c in claims.about(PARCEL, "p-1")], ["approved"])

    def test_the_recipient_claims_for_themself_and_a_rejection_says_why(self):
        mine = self.claim(place=self.home, token=self.asha_token, kind="lost")
        self.assertIsNone(mine["for_place"])
        self.claim()  # the shop's own claim is apart from hers
        self.assertEqual([c["id"] for c in self.op("claims.claim.mine", place=self.home, token=self.asha_token)
                          ["items"]], [mine["id"]])
        with self.assertRaises(Invalid):
            self.op("claims.claim.decide", {"id": str(mine["id"]), "approve": False})
        self.op("claims.claim.decide", {"id": str(mine["id"]), "approve": False, "decision": "It was delivered"})
        self.claim(place=self.home, token=self.asha_token)  # decided: she may claim again

    def test_the_carrier_records_paying_a_persons_claim(self):
        mine = self.claim(place=self.home, token=self.asha_token)
        self.assertEqual(mine["subject_label"], "PARCEL-p-1")  # how people know the thing, kept on the claim
        from siliconie.claims.infrastructure.models import Claim as Row
        Row.objects.filter(id=mine["id"]).update(subject_label="")  # filed before labels were kept
        self.assertEqual(self.op("claims.claim.show", {"id": str(mine["id"])})["subject_label"], "PARCEL-p-1")
        pay = {"id": str(mine["id"]), "reference": "MPESA QX12"}
        with self.assertRaises(Conflict):  # not approved yet
            self.op("claims.claim.pay", pay)
        self.op("claims.claim.decide", {"id": str(mine["id"]), "approve": True})
        paid = self.op("claims.claim.pay", pay)
        self.assertEqual(paid["paid_reference"], "MPESA QX12")
        self.assertIsNotNone(paid["paid_at"])
        told = OutboxEvent.objects.filter(name="claims.claim.paid").last()
        self.assertEqual((told.payload["amount"], told.payload["claimant_person"]), ("20000.00", str(self.asha.id)))
        seen = self.op("claims.claim.mine", place=self.home, token=self.asha_token)["items"][0]
        self.assertIsNotNone(seen["paid_at"])  # she sees it was paid
        with self.assertRaises(Conflict):
            self.op("claims.claim.pay", pay)

    def test_a_places_claim_is_settled_by_balance_not_paid(self):
        filed = self.claim()
        self.op("claims.claim.decide", {"id": str(filed["id"]), "approve": True})
        with self.assertRaises(Conflict):
            self.op("claims.claim.pay", {"id": str(filed["id"])})
        with self.assertRaises(NotFound):  # nor by another place
            self.op("claims.claim.pay", {"id": str(filed["id"])}, place=self.shop)

    def test_who_may_claim_how_much_and_with_what(self):
        stranger_token, stranger = self.auth.issue()
        self.grants.grant(stranger, FILE, self.home)
        with self.assertRaises(Forbidden):
            self.claim(place=self.home, token=stranger_token)
        with self.assertRaises(NotFound):
            self.claim(subject_type="ticket")
        for given in ({"amount": "60000"}, {"currency": "USD"}, {"kind": "stolen"}, {"description": ""},
                      {"files": [self.picture(stranger.id)]}, {"files": [self.picture(self.boss.id, "form.answer")]}):
            with self.assertRaises(Invalid):
                self.claim(**given)

    def test_another_places_claims_cannot_be_reached(self):
        filed = self.claim()
        with self.assertRaises(NotFound):  # the shop is not who it is against
            self.op("claims.claim.show", {"id": str(filed["id"])}, place=self.shop)
        with self.assertRaises(NotFound):
            self.op("claims.claim.decide", {"id": str(filed["id"]), "approve": True}, place=self.shop)
