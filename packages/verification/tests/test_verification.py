from uuid import UUID
from unittest import mock

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.verification.interface import api

from support import VerificationTestCase

PASSED = [{"check": "Number matches the BRELA record", "result": "passed"}]


class Layers(LayerTests):
    package = "siliconie.verification"


class Attacks(AttackTests):
    packages = ["verification"]


class ClaimsTests(VerificationTestCase):
    def setUp(self):
        super().setUp()
        self.amina, self.shop = self.owner("Amina")
        self.staffer = self.reviewer()

    def claim(self, kind="business_registration", **more):
        data = {"kind": kind, "title": "Registered with BRELA", "details": {"number": "123456"},
                "evidence": [{"file": self.file(self.amina, self.shop), "label": "Certificate"}], **more}
        return self.call("verification.claim.submit", data, self.amina, self.shop)

    def test_a_place_s_claim_is_verified_with_its_checks_and_counts_until_its_date(self):
        made = self.claim()
        self.assertEqual((made["status"], len(made["evidence"])), ("submitted", 1))
        self.assertFalse(api.is_verified(self.id_of(self.shop)))
        queue = self.staff("list", {}, self.staffer)["items"]
        self.assertEqual([c["id"] for c in queue], [made["id"]])
        name = str(self.shop.get("name") or self.shop.get("display_name") or "")
        self.assertEqual([c["id"] for c in self.staff("list", {"text": name[:3]}, self.staffer)["items"]],
                         [made["id"]])
        self.assertEqual(self.staff("list", {"text": "no-such-place-anywhere"}, self.staffer)["items"], [])
        self.assertEqual(self.staff("start", {"id": made["id"]}, self.staffer)["status"], "under_review")
        done = self.staff("verify", {"id": made["id"], "checks": PASSED, "method": "registry_lookup",
                                     "valid_until": self.later(365)}, self.staffer)
        self.assertEqual((done["status"], done["checks"][0]["result"]), ("verified", "passed"))
        self.assertTrue(api.is_verified(self.id_of(self.shop), "business_registration"))
        self.assertFalse(api.is_verified(self.id_of(self.shop), "licence"))
        seen = self.call("verification.place.show", {"place": self.shop["id"]}, self.person("Juma"),
                         audience="member")
        self.assertEqual([k["kind"] for k in seen["kinds"]], ["business_registration"])
        self.assertNotIn("details", seen)
        told = Notification.objects.filter(recipient_id=self.amina.id, type="verification.verified")
        self.assertEqual(told.count(), 1)
        later = timezone.now() + timezone.timedelta(days=366)
        with mock.patch("siliconie.verification.application.ports.now", lambda: later), \
                mock.patch("siliconie.verification.interface.shapes.now", lambda: later), \
                mock.patch("siliconie.verification.application.claims.now", lambda: later):
            self.assertFalse(api.is_verified(self.id_of(self.shop)))
            shown = self.call("verification.claim.show", {"id": made["id"]}, self.amina, self.shop)
        self.assertEqual(shown["status"], "expired")

    def test_staff_verify_a_place_by_hand_that_sent_its_documents_another_way(self):
        started = self.staff("upload", {"place": self.shop["id"], "name": "brela.pdf",
                                        "content_type": "application/pdf", "size": 9}, self.staffer)
        sent = self.file(self.staffer, self.shop)  # as if the upload's bytes had arrived
        self.assertTrue(started["file"]["id"])
        done = self.staff("record", {
            "place": self.shop["id"], "kind": "business_registration", "title": "Registered with BRELA",
            "received": "whatsapp", "note": "Certificate sent on WhatsApp, matches BRELA",
            "details": {"number": "123456"}, "evidence": [{"file": sent, "label": "Certificate"}],
            "valid_until": self.later(365)}, self.staffer)
        self.assertEqual((done["status"], done["method"], len(done["evidence"])),
                         ("verified", "document_review", 1))
        self.assertEqual(done["details"]["received"], "whatsapp")
        self.assertTrue(api.is_verified(self.id_of(self.shop), "business_registration"))
        told = Notification.objects.filter(recipient_id=self.amina.id, type="verification.verified")
        self.assertEqual(told.count(), 1)  # the place's owner, as nobody there sent it
        # no files is fine; a claim waiting of that kind is decided instead
        self.assertEqual(self.staff("record", {"place": self.shop["id"], "kind": "tax_registration",
                                               "title": "TIN", "received": "email",
                                               "note": "TIN certificate by email"}, self.staffer)["status"],
                         "verified")
        self.claim(kind="licence")
        with self.assertRaises(Conflict):
            self.staff("record", {"place": self.shop["id"], "kind": "licence", "title": "Licence",
                                  "received": "email", "note": "Licence by email"}, self.staffer)
        with self.assertRaises(Invalid):
            self.staff("record", {"place": self.shop["id"], "kind": "permit", "title": "Permit",
                                  "received": "pigeon", "note": "Came somehow"}, self.staffer)
        with self.assertRaises(Forbidden):  # only staff
            self.call("verification.review.record", {"place": self.shop["id"], "kind": "permit", "title": "P",
                                                     "received": "email", "note": "by email"},
                      self.amina, self.root, audience="platform")

    def test_a_failed_check_or_no_checks_cannot_verify(self):
        made = self.claim()
        with self.assertRaises(Invalid) as no:
            self.staff("verify", {"id": made["id"], "checks": [], "method": "document_review"}, self.staffer)
        self.assertEqual(no.exception.fields, {"checks": "checks_needed"})
        failed = [{"check": "Name matches", "result": "failed", "note": "Different name"}]
        with self.assertRaises(Invalid) as bad:
            self.staff("verify", {"id": made["id"], "checks": failed, "method": "document_review"}, self.staffer)
        self.assertEqual(bad.exception.fields, {"checks": "a_check_failed"})

    def test_a_rejected_claim_says_why_and_goes_back_with_new_evidence(self):
        made = self.claim()
        with self.assertRaises(Invalid):
            self.staff("reject", {"id": made["id"], "note": "no"}, self.staffer)
        out = self.staff("reject", {"id": made["id"], "note": "The certificate is not readable."}, self.staffer)
        self.assertEqual(out["status"], "rejected")
        self.assertEqual(Notification.objects.filter(recipient_id=self.amina.id, type="verification.rejected").count(),
                         1)
        again = self.call("verification.claim.resubmit", {
            "id": made["id"], "evidence": [{"file": self.file(self.amina, self.shop)}]}, self.amina, self.shop)
        self.assertEqual((again["status"], len(again["evidence"]), again["note"]), ("submitted", 2, ""))

    def test_one_claim_of_a_kind_waits_at_a_time_and_can_be_withdrawn(self):
        made = self.claim()
        with self.assertRaises(Conflict) as twice:
            self.claim()
        self.assertEqual(twice.exception.code, "verification_already_open")
        self.call("verification.claim.withdraw", {"id": made["id"]}, self.amina, self.shop)
        self.assertEqual(self.claim()["status"], "submitted")

    def test_nobody_decides_their_own_claim(self):
        self.grant(self.amina, "super_admin", self.root)
        made = self.claim()
        with self.assertRaises(Conflict) as own:
            self.staff("verify", {"id": made["id"], "checks": PASSED, "method": "document_review"}, self.amina)
        self.assertEqual(own.exception.code, "own_verification")

    def test_a_verification_can_be_revoked_and_then_no_longer_counts(self):
        made = self.claim()
        self.staff("verify", {"id": made["id"], "checks": PASSED, "method": "document_review"}, self.staffer)
        self.assertTrue(api.is_verified(self.id_of(self.shop)))
        out = self.staff("revoke", {"id": made["id"], "reason": "The certificate was forged."}, self.staffer)
        self.assertEqual(out["status"], "revoked")
        self.assertFalse(api.is_verified(self.id_of(self.shop)))

    def test_only_a_file_uploaded_for_this_is_taken(self):
        stranger = self.person("Juma")
        with self.assertRaises(Invalid) as bad:
            self.call("verification.claim.submit", {
                "kind": "licence", "title": "Trading licence",
                "evidence": [{"file": self.file(stranger, self.shop)}]}, self.amina, self.shop)
        self.assertEqual(bad.exception.fields, {"evidence": "evidence_file_unknown"})

    def test_reminders_come_before_and_when_a_verification_ends(self):
        made = self.claim()
        self.staff("verify", {"id": made["id"], "checks": PASSED, "method": "document_review",
                              "valid_until": self.later(60)}, self.staffer)
        self.run_reminders(made["id"])
        kinds = sorted(Notification.objects.filter(recipient_id=self.amina.id).values_list("type", flat=True))
        self.assertIn("verification.expiring", kinds)
        self.assertIn("verification.expired", kinds)

    def test_people_and_strangers_see_only_what_is_theirs(self):
        made = self.claim()
        juma = self.person("Juma")
        with self.assertRaises((Forbidden, NotFound)):
            self.call("verification.claim.show", {"id": made["id"]}, juma, self.shop)
        with self.assertRaises(Forbidden):
            self.staff("list", {}, juma)


class BroughtIn(VerificationTestCase):
    def test_claims_decided_elsewhere_are_kept_once_with_their_dates(self):
        amina, shop = self.owner("Amina")
        place = self.id_of(shop)
        then = timezone.now() - timezone.timedelta(days=400)
        first, new = api.bring_in(place, "business_registration", "Old KYC", {"tin": "123"}, "verified",
                                  source="old:7", submitted_at=then, decided_at=then)
        again, new_again = api.bring_in(place, "business_registration", "Old KYC", {}, "verified", source="old:7")
        self.assertEqual((first, new, new_again), (again, True, False))
        self.assertTrue(api.is_verified(place, "business_registration"))
        shown = self.call("verification.claim.list", {}, amina, shop)["items"]
        self.assertEqual([(c["status"], c["submitted_at"][:10]) for c in shown], [("verified", then.date().isoformat())])
        api.bring_in(place, "tax_registration", "Old TIN", {}, "rejected", source="old:8", note="Unreadable")
        self.assertFalse(api.is_verified(place, "tax_registration"))
        with self.assertRaises(ValueError):
            api.bring_in(place, "licence", "x", {}, "revoked", source="old:9")
        paper = self.file(amina, shop)
        api.attach(first, UUID(paper), "tin_docs")
        self.assertEqual(api.evidence_labels(first), {"tin_docs"})
        with self.assertRaises(ValueError):  # a file serves one claim once
            api.attach(first, UUID(paper), "tin_docs")
        shown = self.call("verification.claim.show", {"id": str(first)}, amina, shop)
        self.assertEqual([x["label"] for x in shown["evidence"]], ["tin_docs"])


class OwnClaimsTests(VerificationTestCase):
    def test_a_person_proves_their_id_and_staff_decide_it(self):
        asha, staffer = self.person("Asha"), self.reviewer()
        made = self.mine("submit", {"kind": "identity", "title": "National ID", "details": {"nida": "1990"},
                                    "evidence": [{"file": self.file(asha)}]}, asha)
        self.assertTrue(made["own"])
        self.assertEqual(self.staff("list", {"people": True}, staffer)["items"][0]["id"], made["id"])
        self.staff("verify", {"id": made["id"], "checks": [{"check": "Face matches the photo"}],
                              "method": "video_call"}, staffer)
        self.assertTrue(api.person_is_verified(asha.id, "identity"))
        self.assertEqual(self.mine("standing", {}, asha)["kinds"][0]["kind"], "identity")
        self.assertEqual(len(self.mine("list", {}, asha)["items"]), 1)
        other = self.person("Juma")
        with self.assertRaises(NotFound):
            self.mine("show", {"id": made["id"]}, other)
