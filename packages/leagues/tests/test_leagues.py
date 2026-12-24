from contextlib import ExitStack
from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.leagues.infrastructure import models as m
from siliconie.notifications.models import Notification
from siliconie.payments.interface.providers import Provider, Started

from support import LeaguesTestCase


@plugin("till")
class Till(Provider):
    label = "Till"
    methods = ("mobile_money",)

    def __init__(self):
        self.answer = "succeeded"

    def collect(self, ctx, charge):
        return Started(provider_ref=f"t-{str(charge.id)[:8]}", status=self.answer)


class Layers(LayerTests):
    package = "siliconie.leagues"


class Attacks(AttackTests):
    packages = ["leagues"]


class Leagues(LeaguesTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.club = self.owner("Boss")
        self.people = {}
        for name in ("Asha", "Baraka", "Chausiku"):
            self.people[name] = self.person(name)
            self.join(self.people[name], self.club)
        self.soon = timezone.now() + timedelta(days=1)

    def manage(self, op, data):
        return self.call(f"leagues.{op}", data, self.boss, self.club)

    def member(self, op, data, name="Asha"):
        return self.call(f"leagues.{op}", data, self.people[name], self.club, audience="member")

    def league(self, **extra):
        lg = self.manage("league.set", {"title": "Cup", "starts_at": self.soon.isoformat(),
                                        "ends_at": (self.soon + timedelta(days=7)).isoformat(),
                                        "prizes": [{"place": 1, "title": "Gold", "xp": 100},
                                                   {"place": 2, "title": "Silver"}], **extra})
        self.manage("league.open", {"id": lg["id"]})
        return lg

    def end(self, lg):
        m.League.objects.filter(id=lg["id"]).update(starts_at=timezone.now() - timedelta(days=8),
                                                    ends_at=timezone.now() - timedelta(minutes=1))

    def test_a_match_league_is_played_and_settled(self):
        lg = self.league()
        e = {n: self.member("enter", {"id": lg["id"], "name": f"{n} FC"}, n)["id"] for n in self.people}
        self.assertEqual(self.member("enter", {"id": lg["id"]})["id"], e["Asha"])
        self.manage("match.set", {"league": lg["id"], "home": e["Asha"], "away": e["Baraka"], "home_score": 2,
                                  "away_score": 0})
        self.manage("match.set", {"league": lg["id"], "home": e["Baraka"], "away": e["Chausiku"], "home_score": 1,
                                  "away_score": 1})
        out = self.manage("match.set", {"league": lg["id"], "home": e["Chausiku"], "away": e["Asha"]})
        self.assertEqual([mt["status"] for mt in out["matches"]], ["played", "played", "scheduled"])
        with self.assertRaises(Invalid):
            self.manage("match.set", {"league": lg["id"], "home": e["Asha"], "away": e["Asha"]})
        table = self.member("show", {"id": lg["id"]})["standings"]
        self.assertEqual([(r["name"], r["points"], r["place"]) for r in table],
                         [("Asha FC", 3, 1), ("Chausiku FC", 1, 2), ("Baraka FC", 1, 3)])
        with self.assertRaises(Conflict) as err:
            self.manage("league.settle", {"id": lg["id"]})
        self.assertEqual(err.exception.code, "league_not_ended")
        self.end(lg)
        with self.assertRaises(Conflict):
            self.member("leave", {"id": lg["id"]}, "Baraka")
        self.manage("league.settle", {"id": lg["id"]})
        self.settle()
        mine = self.member("mine", {})["items"][0]
        self.assertEqual((mine["place"], mine["prize"]), (1, "Gold"))
        self.assertTrue(Notification.objects.filter(recipient_id=self.people["Asha"].id,
                                                    title="You won Gold in Cup (place 1)").exists())
        self.assertTrue(Notification.objects.filter(recipient_id=self.people["Baraka"].id,
                                                    title="You finished in place 3 in Cup").exists())
        xp = self.call("achievements.mine", {}, self.people["Asha"], self.club, audience="member")
        self.assertEqual(xp["xp"], 100)
        with self.assertRaises(Conflict):
            self.manage("match.set", {"league": lg["id"], "home": e["Asha"], "away": e["Baraka"]})

    def test_a_game_league_counts_best_scores_during_the_league(self):
        q = self.call("questions.question.create", {"kind": "true_false", "prompt": "Sky blue?",
                                                    "key": {"answer": True}}, self.boss, self.club)["id"]
        g = self.call("games.game.set", {"title": "Sky", "items": [q], "speed_bonus": False}, self.boss,
                      self.club)
        self.call("games.game.open", {"id": g["id"]}, self.boss, self.club)
        with self.assertRaises(Conflict) as err:
            self.manage("league.open", {"id": self.manage("league.set", {
                "title": "No game", "kind": "game", "starts_at": self.soon.isoformat(),
                "ends_at": (self.soon + timedelta(days=1)).isoformat()})["id"]})
        self.assertEqual(err.exception.code, "league_needs_a_game")
        lg = self.league(kind="game", game=g["id"])
        for n in ("Asha", "Baraka"):
            self.member("enter", {"id": lg["id"]}, n)
        m.League.objects.filter(id=lg["id"]).update(starts_at=timezone.now() - timedelta(minutes=5))
        run = self.call("games.play", {"id": g["id"]}, self.people["Baraka"], self.club, audience="member")
        self.call("games.answer", {"id": run["id"], "question": q, "answer": {"answer": True}},
                  self.people["Baraka"], self.club, audience="member")
        table = self.member("show", {"id": lg["id"]})["standings"]
        self.assertEqual([(r["name"], r["score"], r["played"], r["place"]) for r in table],
                         [("Baraka", 100, True, 1), ("Asha", 0, False, 2)])
        with self.assertRaises(Conflict) as err:
            self.member("enter", {"id": lg["id"]}, "Chausiku")
        self.assertEqual(err.exception.code, "entries_closed")

    def test_paid_entry_waits_for_payment_and_lapses(self):
        lg = self.league(fee="5000", max_entrants=2)
        x = self.member("enter", {"id": lg["id"], "account": "+255712345678"})
        self.assertEqual((x["status"], x["amount"]), ("confirmed", "5000.00"))
        self.till.answer = "sent"
        wait = self.member("enter", {"id": lg["id"], "account": "+255700000000"}, "Baraka")
        self.assertEqual(wait["status"], "pending")
        with self.assertRaises(Conflict) as err:
            self.member("enter", {"id": lg["id"], "account": "+255700000001"}, "Chausiku")
        self.assertEqual(err.exception.code, "league_full")
        with self.assertRaises(Conflict):
            self.member("leave", {"id": lg["id"]})
        Job.objects.filter(operation="leagues.entry.expire").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(m.Entry.objects.get(id=wait["id"]).status, "withdrawn")
        with self.assertRaises(Conflict):
            self.manage("league.set", {"id": lg["id"], "fee": "1"})
        self.manage("league.cancel", {"id": lg["id"]})
        self.settle()
        self.assertTrue(Notification.objects.filter(recipient_id=self.people["Asha"].id,
                                                    title="Cup was called off").exists())

    def test_strangers_drafts_and_staff_entries(self):
        lg = self.manage("league.set", {"title": "Draft"})
        with self.assertRaises(NotFound):
            self.member("show", {"id": lg["id"]})
        lg = self.league()
        stranger = self.person("Stranger")
        with self.assertRaises(NotFound):
            self.call("leagues.enter", {"id": lg["id"]}, stranger, self.club, audience="member")
        with self.assertRaises(NotFound):
            self.manage("entry.add", {"league": lg["id"], "person": str(stranger.id)})
        x = self.manage("entry.add", {"league": lg["id"], "person": str(self.people["Chausiku"].id),
                                      "name": "Team C"})
        self.assertEqual((x["status"], x["name"]), ("confirmed", "Team C"))
        self.manage("entry.remove", {"id": x["id"]})
        boss, other = self.owner("Other boss")
        with self.assertRaises(NotFound):
            self.call("leagues.league.show", {"id": lg["id"]}, boss, other)
