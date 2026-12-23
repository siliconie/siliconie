from datetime import timedelta

from django.utils import timezone

from siliconie.ballots.infrastructure import models as m
from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import BallotsTestCase


class Layers(LayerTests):
    package = "siliconie.ballots"


class Attacks(AttackTests):
    packages = ["ballots"]


def opts(*labels):
    return [{"label": x} for x in labels]


class BallotTests(BallotsTestCase):
    def setUp(self):
        super().setUp()
        self.chair, self.club = self.owner("Chair")
        self.voters = [self.person(n) for n in ("Amina", "Baraka", "Chausiku")]
        for p in self.voters:
            self.join(p, self.club)

    def manage(self, op, data=None):
        return self.call(f"ballots.ballot.{op}", data, self.chair, self.club)

    def member(self, op, data, who):
        return self.call(op, data, who, self.club, audience="member")

    def vote(self, who, ballot, *options):
        return self.member("ballots.ballot.vote", {"id": ballot["id"], "options": [o["id"] for o in options]}, who)

    def test_a_secret_vote_counts_papers_but_never_says_whose(self):
        b = self.manage("create", {"title": "Raise dues to 5,000?", "kind": "vote", "quorum": 50})
        self.assertEqual([o["label"] for o in b["options"]], ["Yes", "No"])
        b = self.manage("open", {"id": b["id"]})
        self.assertEqual((b["status"], b["eligible"]), ("open", 4))  # the chair is a member too
        yes, no = b["options"]
        self.assertTrue(Notification.objects.filter(type="ballots.ballot", recipient_id=self.voters[0].id).exists())

        self.vote(self.voters[0], b, yes)
        self.vote(self.voters[1], b, yes)
        mine = self.vote(self.voters[2], b, no)
        self.assertEqual((mine["my_choices"], mine["voted_at"] is not None), ([], True))
        self.assertNotIn("result", mine)  # no count for voters until it closes
        with self.assertRaises(Conflict) as again:
            self.vote(self.voters[2], b, yes)
        self.assertEqual(again.exception.code, "already_voted")
        self.assertFalse(m.Choice.objects.exclude(person_id=None).exists())  # papers name nobody

        turnout = self.manage("turnout", {"id": b["id"], "voted": True})["items"]
        self.assertEqual(len(turnout), 3)
        self.assertNotIn("options", turnout[0])

        done = self.manage("close", {"id": b["id"]})
        r = done["result"]
        self.assertEqual((r["cast"], r["turnout"], r["quorum_met"], r["winners"]), (3, 75.0, True, [yes["id"]]))
        self.assertEqual([c["votes"] for c in r["counts"]], [2, 1])
        shown = self.member("ballots.mine.show", {"id": b["id"]}, self.voters[0])
        self.assertEqual(shown["result"]["winners"], [yes["id"]])

    def test_an_open_poll_lets_people_change_their_mind_and_shows_the_count_live(self):
        b = self.manage("create", {"title": "Where should we meet?", "secret": False, "live": True,
                                   "options": opts("Hall", "Park", "Online"), "choice": "many", "most": 2})
        b = self.manage("open", {"id": b["id"]})
        hall, park, online = b["options"]
        first = self.vote(self.voters[0], b, hall, park)
        self.assertEqual(sorted(first["my_choices"]), sorted([hall["id"], park["id"]]))
        self.assertEqual(first["result"]["counts"][0]["votes"], 1)
        changed = self.vote(self.voters[0], b, online)
        self.assertEqual(changed["my_choices"], [online["id"]])
        with self.assertRaises(Invalid) as too_many:
            self.vote(self.voters[1], b, hall, park, online)
        self.assertEqual(too_many.exception.fields, {"options": "too_many_chosen"})
        self.assertEqual(self.manage("show", {"id": b["id"]})["result"]["cast"], 1)

    def test_only_listed_people_vote_and_too_few_votes_leave_no_result(self):
        a, b_, c = self.voters
        made = self.manage("create", {"title": "Treasurer", "kind": "election", "voters": "listed",
                                      "people": [a.id, b_.id], "quorum": 100,
                                      "options": [{"label": "Amina", "person": a.id},
                                                  {"label": "Baraka", "person": b_.id}]})
        made = self.manage("open", {"id": made["id"]})
        self.assertEqual(made["eligible"], 2)
        with self.assertRaises(NotFound):
            self.vote(c, made, made["options"][0])
        self.vote(a, made, made["options"][1])
        r = self.manage("close", {"id": made["id"]})["result"]
        self.assertEqual((r["quorum_met"], r["winners"]), (False, []))
        listed = self.member("ballots.mine.list", {}, a)["items"]
        self.assertEqual([x["id"] for x in listed], [made["id"]])
        self.assertEqual(self.member("ballots.mine.list", {}, c)["items"], [])

    def test_bad_ballots_are_refused_and_a_tie_names_no_winner(self):
        with self.assertRaises(Invalid) as one:
            self.manage("open", {"id": self.manage("create", {"title": "Only one", "options": opts("A")})["id"]})
        self.assertEqual(one.exception.fields, {"options": "two_options_at_least"})
        with self.assertRaises(Invalid) as people:
            self.manage("open", {"id": self.manage("create", {"title": "Chair", "kind": "election",
                                                              "options": opts("A", "B")})["id"]})
        self.assertEqual(people.exception.fields, {"options": "candidates_are_people"})
        stranger = self.person("Stranger")
        with self.assertRaises(Invalid):
            self.manage("create", {"title": "X", "voters": "listed", "people": [stranger.id], "options": opts("A", "B")})

        b = self.manage("open", {"id": self.manage("create", {"title": "Colour", "options": opts("Red", "Blue")})["id"]})
        red, blue = b["options"]
        self.vote(self.voters[0], b, red)
        self.vote(self.voters[1], b, blue)
        r = self.manage("close", {"id": b["id"]})["result"]
        self.assertEqual((r["tie"], r["winners"]), (True, []))
        with self.assertRaises(Conflict):
            self.vote(self.voters[2], b, red)

    def test_a_scheduled_ballot_opens_and_closes_on_its_own_and_reminds_who_has_not_voted(self):
        soon = timezone.now() + timedelta(days=3)
        b = self.manage("create", {"title": "AGM motion", "options": opts("For", "Against"),
                                   "opens_at": (timezone.now() + timedelta(hours=1)).isoformat(),
                                   "closes_at": soon.isoformat()})
        b = self.manage("open", {"id": b["id"]})
        self.assertEqual(b["status"], "scheduled")
        from siliconie.ballots.infrastructure.models import Ballot
        from siliconie.kernel.models import Job

        Ballot.objects.filter(id=b["id"]).update(opens_at=timezone.now())  # as if the hour had passed
        Job.objects.filter(operation="ballots.ballot.open_due").update(run_at=timezone.now())
        self.settle()
        b = self.manage("show", {"id": b["id"]})
        self.assertEqual(b["status"], "open")
        self.vote(self.voters[0], b, b["options"][0])
        Notification.objects.all().delete()
        Job.objects.filter(operation="ballots.ballot.remind").update(run_at=timezone.now())
        self.settle()
        told = set(Notification.objects.filter(type="ballots.ballot").values_list("recipient_id", flat=True))
        self.assertIn(self.voters[1].id, told)
        self.assertNotIn(self.voters[0].id, told)
        Ballot.objects.filter(id=b["id"]).update(closes_at=timezone.now())
        Job.objects.filter(operation="ballots.ballot.close_due").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(self.manage("show", {"id": b["id"]})["status"], "closed")

    def test_a_ballot_called_off_tells_voters_and_erasing_unnames_open_choices(self):
        b = self.manage("open", {"id": self.manage("create", {"title": "Trip", "secret": False,
                                                              "options": opts("Zanzibar", "Arusha")})["id"]})
        self.vote(self.voters[0], b, b["options"][0])
        from siliconie.ballots.application import personal

        self.assertEqual(len(personal.export(None, self.voters[0].id)["choices"]), 1)
        self.assertEqual(personal.erase(None, self.voters[0].id), 1)
        self.assertEqual(personal.export(None, self.voters[0].id)["choices"], [])
        gone = self.manage("cancel", {"id": b["id"], "reason": "Not enough money"})
        self.assertEqual((gone["status"], gone["reason"]), ("cancelled", "Not enough money"))
        self.assertTrue(Notification.objects.filter(type="ballots.ballot", title__startswith="Voting was called off")
                        .exists())
