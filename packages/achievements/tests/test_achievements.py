from datetime import timedelta

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.achievements.application import earning
from siliconie.achievements.infrastructure import models as m
from siliconie.achievements.interface import api as achievements

from support import AchievementsTestCase


class Layers(LayerTests):
    package = "siliconie.achievements"


class Attacks(AttackTests):
    packages = ["achievements"]


class Base(AchievementsTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.asha = self.person("Asha")
        self.join(self.asha, self.school)

    def give(self, xp, key, reason="lesson.done", who=None):
        with system_context(self.id_of(self.school)) as ctx:
            return achievements.award(ctx, (who or self.asha).id, xp, reason, key)

    def mine(self, who=None):
        return self.call("achievements.mine", {}, who or self.asha, self.school, audience="member")


class Earning(Base):
    def test_xp_counts_once_makes_levels_and_rule_badges(self):
        self.call("achievements.badge.set", {"code": "level-2", "name": "Rising", "rule": "level", "value": 2},
                  self.head, self.school)
        self.call("achievements.badge.set", {"code": "three-lessons", "name": "Keen", "rule": "count", "value": 3,
                                             "reason": "lesson.done"}, self.head, self.school)
        self.assertTrue(self.give(60, "lesson:1")["awarded"])
        self.assertFalse(self.give(60, "lesson:1")["awarded"])
        self.give(60, "lesson:2")
        got = self.mine()
        self.assertEqual((got["xp"], got["level"], got["next_level_xp"], got["streak"]), (120, 2, 300, 1))
        self.assertEqual([b["code"] for b in got["badges"]], ["level-2"])
        self.assertEqual([b["code"] for b in got["to_earn"]], ["three-lessons"])
        self.give(5, "lesson:3")
        self.assertEqual([b["name"] for b in self.mine()["badges"]], ["Rising", "Keen"])
        titles = set(Notification.objects.filter(recipient_id=self.asha.id).values_list("title", flat=True))
        self.assertEqual(titles, {"You reached level 2", "You earned the Rising badge", "You earned the Keen badge"})
        with self.assertRaises(Conflict):
            self.call("achievements.badge.remove", {"id": self.call("achievements.badge.list", {}, self.head,
                                                                    self.school)["items"][0]["id"]},
                      self.head, self.school)

    def test_streaks_run_day_by_day_and_break(self):
        self.give(1, "a")
        row = m.Progress.objects.get(person_id=self.asha.id)
        with system_context(self.id_of(self.school)) as ctx:
            day = earning.today(ctx)
        m.Progress.objects.filter(id=row.id).update(last_day=day - timedelta(days=1), streak=4, best_streak=4)
        self.give(1, "b")
        self.assertEqual((self.mine()["streak"], self.mine()["best_streak"]), (5, 5))
        m.Progress.objects.filter(id=row.id).update(last_day=day - timedelta(days=3))
        self.assertEqual(self.mine()["streak"], 0)
        self.give(1, "c")
        self.assertEqual((self.mine()["streak"], self.mine()["best_streak"]), (1, 5))

    def test_badges_by_hand_and_the_leaderboard(self):
        self.call("achievements.badge.set", {"code": "helper", "name": "Helper", "icon": "🤝"}, self.head,
                  self.school)
        with self.assertRaises(Invalid) as err:
            self.call("achievements.badge.set", {"code": "Helper", "name": "Again"}, self.head, self.school)
        self.assertEqual(err.exception.fields, {"code": "badge_code_taken"})
        with self.assertRaises(Invalid) as err:
            self.call("achievements.badge.set", {"code": "big", "name": "Big", "rule": "xp"}, self.head, self.school)
        self.assertEqual(err.exception.fields, {"value": "badge_needs_a_value"})
        self.call("achievements.grant", {"person": str(self.asha.id), "code": "helper", "note": "Tidied the lab"},
                  self.head, self.school)
        with self.assertRaises(Conflict):
            self.call("achievements.grant", {"person": str(self.asha.id), "code": "helper"}, self.head, self.school)
        juma = self.person("Juma")
        self.join(juma, self.school)
        self.give(50, "x", who=juma)
        self.call("achievements.give", {"person": str(self.asha.id), "xp": 20}, self.head, self.school)
        board = self.call("achievements.board", {}, self.asha, self.school, audience="member")["items"]
        self.assertEqual([(r["name"], r["xp"], r["place"]) for r in board], [("Juma", 50, 1), ("Asha", 20, 2)])
        self.call("kernel.settings.set", {"key": "achievements.leaderboard", "value": False}, self.head, self.school)
        with self.assertRaises(NotFound):
            self.call("achievements.board", {}, self.asha, self.school, audience="member")
        self.call("achievements.revoke", {"person": str(self.asha.id), "code": "helper"}, self.head, self.school)
        self.assertEqual(self.mine()["badges"], [])

    def test_a_finished_quiz_earns_xp(self):
        q1 = self.call("questions.question.create", {"kind": "true_false", "prompt": "Sky blue?",
                                                     "key": {"answer": True}}, self.head, self.school)["id"]
        quiz = self.call("quizzes.quiz.create", {"title": "Q", "items": [q1], "pass_percent": 50}, self.head,
                         self.school)
        self.call("quizzes.quiz.open", {"id": quiz["id"]}, self.head, self.school)
        a = self.call("quizzes.start", {"id": quiz["id"]}, self.asha, self.school, audience="member")
        self.call("quizzes.answer", {"id": a["id"], "question": q1, "answer": {"answer": True}}, self.asha,
                  self.school, audience="member")
        self.call("quizzes.submit", {"id": a["id"]}, self.asha, self.school, audience="member")
        got = self.mine()
        self.assertEqual(got["xp"], 10)
        self.assertEqual([r["reason"] for r in got["recent"]], ["quiz.passed", "quiz.finished"])
