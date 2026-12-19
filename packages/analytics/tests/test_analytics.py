import json
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.core.serializers.json import DjangoJSONEncoder
from django.test import SimpleTestCase
from django.utils import timezone

from siliconie.kernel import Credentials, Forbidden, Invalid, Request, execute, registry
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import LayerTests

from siliconie.analytics.application import rollups
from siliconie.analytics.application.ports import store
from siliconie.analytics.domain import entities as e
from siliconie.analytics.domain import rules
from siliconie.analytics.domain.errors import Rejected
from siliconie.analytics.infrastructure import models as m
from siliconie.analytics.interface import api
from support import CommerceTestCase

CHROME = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 "
          "Mobile Safari/537.36")
LISTING = "surfacing.listing"


class Layers(LayerTests):
    package = "siliconie.analytics"


class Rules(SimpleTestCase):
    def test_routes_keep_their_shape_and_never_their_values(self):
        self.assertEqual(rules.normalize_route("/listing/0b9d3c2e-1f7a-4a8b-9c1d-2e3f4a5b6c7d?ref=x#top"),
                         "/listing/:id")
        self.assertEqual(rules.normalize_route("/orders/ORD-12345/asha@example.com"), "/orders/ord-12345/:id")
        self.assertEqual(rules.normalize_route("market/Search/1234567"), "/market/search/:id")

    def test_text_is_scrubbed_of_what_could_name_someone(self):
        self.assertEqual(rules.normalize_query("Asha@Example.com rice +255 712 345 678"), "[email] rice [phone]")

    def test_the_user_agent_is_reduced_to_the_kind_of_device(self):
        self.assertEqual(rules.device_of(CHROME), {"device": "mobile", "browser": "chrome", "os": "android"})
        self.assertTrue(rules.is_bot("Googlebot/2.1"))
        self.assertTrue(rules.is_bot(""))
        self.assertFalse(rules.is_bot(CHROME))

    def test_a_browser_may_send_only_what_its_kind_carries(self):
        now = timezone.now()
        with self.assertRaises(Rejected):
            rules.clean({"kind": "purchase"}, now)  # only the server records purchases
        with self.assertRaises(Rejected):
            rules.clean({"kind": "page_view", "query": "rice"}, now)
        with self.assertRaises(Rejected):
            rules.clean({"kind": "view", "subject_type": LISTING}, now)
        with self.assertRaises(Rejected):
            rules.clean({"kind": "page_view", "at": (now - timedelta(days=3)).isoformat()}, now)
        with self.assertRaises(Rejected):
            rules.clean({"kind": "click", "props": {"Name": "x"}}, now)
        found = rules.clean({"kind": "search", "query": " Rice  1kg ", "results": 0}, now)
        self.assertEqual((found["query"], found["results"]), ("rice 1kg", 0))

    def test_keys_are_stable_and_change_with_their_version(self):
        person = uuid4()
        self.assertEqual(rules.key_for(b"s", 1, person), rules.key_for(b"s", 1, person))
        self.assertNotEqual(rules.key_for(b"s", 1, person), rules.key_for(b"s", 2, person))
        self.assertNotIn(person.hex, rules.key_for(b"s", 1, person))


class Analytics(CommerceTestCase):
    def send(self, events, *, token=None, visitor=None, consent="analytics", batch=None, dnt=False, ua=CHROME,
             session=None):
        values = {"user-agent": ua}
        if token:
            values["authorization"] = f"Bearer {token}"
        data = {"events": events, "visitor": str(visitor) if visitor else None, "consent": consent, "dnt": dnt,
                "batch": str(batch) if batch else None, "session": session}
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation="analytics.collect", input=data, container=self.root.id,
                                  audience="member", credentials=Credentials(values, "203.0.113.9"))).data
        return json.loads(json.dumps(out, cls=DjangoJSONEncoder))

    def test_without_consent_events_are_only_counted(self):
        out = self.send([{"kind": "page_view", "route": "/market"}], visitor=uuid4(), consent="essential")
        self.assertEqual((out["accepted"], out["session"]), (1, None))
        row = m.Event.objects.get()
        self.assertIsNone(row.visitor)
        self.assertEqual((row.key, row.route), ("", "/market"))
        self.assertEqual(m.Session.objects.count(), 0)

    def test_do_not_track_means_essential_even_when_the_browser_says_more(self):
        out = self.send([{"kind": "page_view", "route": "/"}], visitor=uuid4(), consent="personalisation", dnt=True)
        self.assertEqual(out["consent"], "essential")
        self.assertIsNone(m.Event.objects.get().visitor)

    def test_a_signed_in_person_is_kept_under_a_key_never_their_id(self):
        asha, token = self.person("Asha")
        visitor = uuid4()
        before = self.send([{"kind": "page_view", "route": "/market"}], visitor=visitor)  # before signing in
        out = self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "abc"}], token=token,
                        visitor=visitor, session=before["session"])
        self.assertEqual(out["accepted"], 1)
        row = m.Event.objects.get(kind="view")
        self.assertEqual(len(row.key), 32)
        self.assertNotIn(str(asha.id), json.dumps(list(m.Event.objects.values()), cls=DjangoJSONEncoder))
        self.assertTrue(m.Link.objects.filter(visitor=visitor, person_id=asha.id).exists())
        self.assertEqual(m.Session.objects.get().device, "mobile")
        self.assertEqual(before["session"], out["session"])  # the same visit, before and after signing in

    def test_a_resent_batch_counts_once_and_bad_events_are_dropped(self):
        batch = uuid4()
        events = [{"kind": "page_view", "route": "/"}, {"kind": "purchase", "subject_type": LISTING,
                                                         "subject_id": "x"}]
        out = self.send(events, visitor=uuid4(), batch=batch)
        self.assertEqual((out["accepted"], out["rejected"]), (1, 1))
        again = self.send(events, visitor=uuid4(), batch=batch)
        self.assertTrue(again["duplicate"])
        self.assertEqual(m.Event.objects.count(), 1)
        with self.assertRaises(Invalid):
            self.send([{"kind": "page_view"}] * 51, visitor=uuid4())

    def test_bots_are_kept_apart_and_left_out_of_counts(self):
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "a"}], visitor=uuid4(), ua="Googlebot/2.1")
        self.assertTrue(m.Event.objects.get().bot)
        rollups.rollup(timezone.now().date())
        self.assertEqual(m.ItemDay.objects.count(), 0)

    def test_choosing_essential_deletes_the_history(self):
        asha, token = self.person("Asha")
        visitor = uuid4()
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "a"}], token=token, visitor=visitor)
        self.assertEqual(self.call("analytics.consent.show", token=token)["level"], "analytics")
        out = self.call("analytics.consent.set", {"level": "essential"}, token=token)
        self.assertEqual((out["level"], out["chosen"]), ("essential", True))
        self.assertEqual(m.Event.objects.count(), 0)
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "a"}], token=token, visitor=visitor,
                  consent="personalisation")
        row = m.Event.objects.get()
        self.assertEqual((row.key, row.visitor), ("", None))  # what they chose wins over what the browser says
        with self.assertRaises(Invalid):
            self.call("analytics.consent.set", {"level": "everything"}, token=token)

    def test_a_place_counts_its_things_and_searches_and_its_staff_see_them(self):
        owner, token, place = self.owner("Juma")
        place_id = place["id"]
        asha, asha_token = self.person("Asha")
        visitor = uuid4()
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "rice", "place": place_id},
                   {"kind": "search", "query": "Rice", "results": 3, "place": place_id},
                   {"kind": "search", "query": "mchele bora", "results": 0, "place": place_id},
                   {"kind": "click", "query": "rice", "position": 1, "place": place_id}], visitor=visitor)
        self.send([{"kind": "add_to_cart", "subject_type": LISTING, "subject_id": "rice", "place": place_id,
                    "value": "3500"}], token=asha_token, visitor=uuid4())
        api.record(e.PURCHASE, LISTING, "rice", person=asha.id, container=place_id, value=Decimal("3500"))
        rollups.rollup(timezone.now().date())
        report = self.call("analytics.place.report", {"days": 7}, token=token, container=place_id, audience="manage")
        self.assertEqual(report["totals"], {"view": 1, "add_to_cart": 1, "purchase": 1})
        self.assertEqual(report["revenue"], "3500.0000")
        self.assertEqual([s["rate"] for s in report["funnel"][1:]], [1.0, 1.0])
        self.assertEqual(report["top"][0]["id"], "rice")
        self.assertEqual(report["searches"]["total"], 2)
        self.assertEqual(report["searches"]["no_results"][0]["query"], "mchele bora")
        self.assertEqual(next(q for q in report["searches"]["top"] if q["query"] == "rice")["clicks"], 1)
        self.assertEqual(len(report["days"]), 7)
        with self.assertRaises(Forbidden):  # a customer is not the place's staff
            self.call("analytics.place.report", {"days": 7}, token=asha_token, container=place_id,
                      audience="manage")
        with self.assertRaises(Forbidden):
            self.call("analytics.platform.report", {"days": 7}, token=token, audience="platform")

    def test_counting_a_day_again_gives_the_same_rows(self):
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "a"}], visitor=uuid4())
        today = timezone.now().date()
        rollups.rollup(today)
        rollups.rollup(today)
        self.assertEqual(m.ItemDay.objects.get().counts, {"view": 1})

    def test_one_browser_repeating_a_view_counts_as_one_viewer(self):
        """Views come from browsers and can be made up: each person counts once a day, and a batch can say a
        thing was viewed only once."""
        one, other = uuid4(), uuid4()
        view = {"kind": "view", "subject_type": LISTING, "subject_id": "rice"}
        out = self.send([view] * 50, visitor=one)
        self.assertEqual((out["accepted"], out["rejected"]), (1, 49))
        for _ in range(5):
            self.send([view], visitor=one)
        self.send([view], visitor=other)
        self.send([view], consent="essential")  # nobody we can tell apart: kept, never counted
        rollups.rollup(timezone.now().date())
        self.assertEqual(m.ItemDay.objects.get().counts, {"view": 2})

    def test_recommendations_follow_what_people_take_together_and_only_with_consent(self):
        # Two visits view a and b together; another views a and c. Someone bought b and d.
        for pair in (("a", "b"), ("a", "b"), ("a", "c")):
            self.send([{"kind": "view", "subject_type": LISTING, "subject_id": x} for x in pair], visitor=uuid4())
        buyer, _ = self.person("Neema")
        for x in ("b", "d"):
            api.record(e.PURCHASE, LISTING, x, person=buyer.id)
        rollups.nightly()
        self.assertEqual(api.similar("a")[:2], ["b", "c"])
        self.assertEqual(api.similar("b")[0], "d")  # bought together counts more than viewed together
        asha, token = self.person("Asha")
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "a"}], token=token, visitor=uuid4())
        rollups.nightly()
        out = self.call("analytics.recommend", token=token)
        self.assertEqual(out["how"], "trending")  # analytics, not personalisation: what is popular, not hers
        self.call("analytics.consent.set", {"level": "personalisation"}, token=token)
        out = self.call("analytics.recommend", token=token)
        self.assertEqual(out["how"], "personal")
        self.assertEqual(out["items"][0]["id"], "b")
        anonymous = self.call("analytics.recommend")
        self.assertEqual(anonymous["how"], "trending")
        self.assertEqual(self.call("analytics.trending")["items"][0]["id"], "b")  # bought counts more than viewed

    def test_surfacing_asks_analytics_for_its_feeds(self):
        found = registry.active("surfacing.recommender")
        self.assertEqual([type(x).__name__ for x in found], ["Recommender"])

    def test_engagement_and_purchases_are_recorded_by_the_server(self):
        from siliconie.analytics.infrastructure import engaging

        asha, _ = self.person("Asha")
        event = type("Saved", (), {"target_type": LISTING, "target_id": "a", "person": asha.id,
                                   "container": self.root.id})()
        engaging.saved(None, event)
        row = m.Event.objects.get()
        self.assertEqual((row.kind, row.source, row.verified, len(row.key)), ("save", "server", True, 32))

    def test_experiments_show_each_person_the_same_version(self):
        staff, token = self.person("Staff")
        self.grant_command(staff, "analyst")
        out = self.call("analytics.experiment.start", {"code": "card-price", "variants": [
            {"code": "a", "weight": 1}, {"code": "b", "weight": 1}]}, token=token, audience="platform")
        self.assertTrue(out["active"])
        visitor = uuid4()
        first = self.call("analytics.experiment.variant", {"code": "card-price", "visitor": str(visitor)})["variant"]
        for _ in range(3):
            again = self.call("analytics.experiment.variant", {"code": "card-price", "visitor": str(visitor)})
            self.assertEqual(again["variant"], first)
        self.send([{"kind": "exposure", "component": "experiment.card-price", "props": {"variant": first}}],
                  visitor=visitor)
        results = self.call("analytics.experiment.results", {"code": "card-price"}, token=token, audience="platform")
        self.assertEqual(results["results"], [{"variant": first, "exposed": 1, "converted": 0, "rate": 0.0}])
        with self.assertRaises(Invalid):
            self.call("analytics.experiment.start", {"code": "x", "variants": []}, token=token, audience="platform")
        self.call("analytics.experiment.end", {"code": "card-price"}, token=token, audience="platform")
        self.assertIsNone(self.call("analytics.experiment.variant", {"code": "card-price"})["variant"])
        report = self.call("analytics.platform.report", {"days": 7}, token=token, audience="platform")
        self.assertEqual(report["traffic"]["sessions"], 1)

    def test_old_raw_events_are_pruned_and_daily_counts_stay(self):
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "a"}], visitor=uuid4())
        rollups.rollup(timezone.now().date())
        m.Event.objects.update(at=timezone.now() - timedelta(days=100))
        out = rollups.prune()
        self.assertEqual(out["events"], 1)
        self.assertEqual(m.ItemDay.objects.count(), 1)

    def test_a_person_can_take_their_data_and_have_it_erased(self):
        asha, token = self.person("Asha")
        visitor = uuid4()
        self.send([{"kind": "page_view", "route": "/market"}], visitor=visitor)
        self.send([{"kind": "view", "subject_type": LISTING, "subject_id": "a"}], token=token, visitor=visitor)
        self.call("analytics.consent.set", {"level": "personalisation"}, token=token)
        kept = next(x for x in personal_data.all() if x.name == "analytics.events")  # as the kernel calls it
        here = self.ctx(asha, self.root.id)
        data = kept.export(here, asha.id)
        self.assertEqual(data["consent"], "personalisation")
        self.assertEqual([x["kind"] for x in data["events"]], ["page_view", "view"])  # before sign-in too
        self.assertEqual(int(kept.erase(here, asha.id)), 4)  # two events, a browser and the consent
        self.assertEqual(m.Event.objects.count(), 0)
        self.assertEqual((m.Link.objects.count(), m.Consent.objects.count()), (0, 0))
        self.assertIsNone(store().consents.get(asha.id))
