from datetime import timedelta

from django.utils import timezone

from siliconie.games.infrastructure import models as m
from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests

from support import GamesTestCase


class Layers(LayerTests):
    package = "siliconie.games"


class Attacks(AttackTests):
    packages = ["games"]


class Playing(GamesTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.asha = self.person("Asha")
        self.join(self.asha, self.school)
        self.qs = [self.call("questions.question.create", {"kind": "true_false", "prompt": f"Is {n} even?",
                                                           "key": {"answer": n % 2 == 0}}, self.head,
                             self.school)["id"] for n in (2, 3, 4)]
        self.truth = {q: n % 2 == 0 for q, n in zip(self.qs, (2, 3, 4))}
        self.game = self.call("games.game.set", {"title": "Evens", "items": self.qs, "lives": 2, "seconds": 20,
                                                 "plays": 2}, self.head, self.school)

    def me(self, op, data, who=None):
        return self.call(f"games.{op}", data, who or self.asha, self.school, audience="member")

    def reply(self, run, right=True):
        q = run["current"]["question"]["id"]
        return self.me("answer", {"id": run["id"], "question": q,
                                  "answer": {"answer": self.truth[q] if right else not self.truth[q]}})

    def test_a_run_scores_with_a_speed_bonus_and_counts_towards_the_board(self):
        with self.assertRaises(Conflict):
            self.call("games.game.open", {"id": self.call("games.game.set", {"title": "Empty"}, self.head,
                                                                              self.school)["id"]},
                      self.head, self.school)
        self.call("games.game.open", {"id": self.game["id"]}, self.head, self.school)
        self.assertEqual([g["title"] for g in self.me("catalog", {})["items"]], ["Evens"])
        run = self.me("play", {"id": self.game["id"]})
        self.assertEqual((run["current"]["number"], run["current"]["of"], run["lives_left"]), (1, 3, 2))
        self.assertNotIn("key", run["current"]["question"])
        self.assertEqual(self.me("play", {"id": self.game["id"]})["id"], run["id"])
        run = self.reply(run)
        self.assertTrue(run["last"]["correct"])
        self.assertGreater(run["last"]["points"], 100)
        with self.assertRaises(Conflict) as err:
            self.me("answer", {"id": run["id"], "question": self.qs[0] if run["current"]["question"]["id"]
                               != self.qs[0] else self.qs[1], "answer": {"answer": True}})
        self.assertEqual(err.exception.code, "not_the_current_question")
        m.Run.objects.filter(id=run["id"]).update(asked_at=timezone.now() - timedelta(seconds=60))
        run = self.reply(run)
        self.assertEqual((run["last"]["late"], run["last"]["points"], run["lives_left"]), (True, 0, 1))
        run = self.reply(run)
        self.assertEqual((run["status"], run["correct"], run["current"]), ("finished", 2, None))
        board = self.me("board", {"id": self.game["id"]})["items"]
        self.assertEqual([(b["name"], b["score"]) for b in board], [("Asha", run["score"])])
        xp = self.call("achievements.mine", {}, self.asha, self.school, audience="member")
        self.assertEqual(xp["xp"], 4)

    def test_lives_run_out_and_plays_are_limited(self):
        self.call("games.game.open", {"id": self.game["id"]}, self.head, self.school)
        for _ in range(2):
            run = self.me("play", {"id": self.game["id"]})
            run = self.reply(run, right=False)
            run = self.reply(run, right=False)
            self.assertEqual((run["status"], run["lives_left"], run["answered"]), ("out", 0, 2))
            with self.assertRaises(Conflict):
                self.reply({"id": run["id"], "current": {"question": {"id": self.qs[0]}}})
        with self.assertRaises(Conflict) as err:
            self.me("play", {"id": self.game["id"]})
        self.assertEqual(err.exception.code, "no_plays_left")
        self.assertEqual(len(self.call("games.runs", {"id": self.game["id"]}, self.head, self.school)["items"]), 2)
        with self.assertRaises(Conflict):
            self.call("games.game.remove", {"id": self.game["id"]}, self.head, self.school)

    def test_written_questions_strangers_and_drafts(self):
        w = self.call("questions.question.create", {"kind": "written", "prompt": "Why?"}, self.head,
                      self.school)["id"]
        with self.assertRaises(Invalid) as err:
            self.call("games.game.set", {"id": self.game["id"], "items": [w]}, self.head, self.school)
        self.assertEqual(err.exception.fields, {"items": "written_not_in_games"})
        with self.assertRaises(NotFound):
            self.me("play", {"id": self.game["id"]})
        self.call("games.game.open", {"id": self.game["id"]}, self.head, self.school)
        stranger = self.person("Stranger")
        with self.assertRaises(NotFound):
            self.me("play", {"id": self.game["id"]}, stranger)
        run = self.me("play", {"id": self.game["id"]})
        with self.assertRaises(NotFound):
            self.me("run", {"id": run["id"]}, stranger)
        boss, other = self.owner("Other head")
        with self.assertRaises(NotFound):
            self.call("games.game.show", {"id": self.game["id"]}, boss, other)
