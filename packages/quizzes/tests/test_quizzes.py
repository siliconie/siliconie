from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.quizzes.application import taking
from siliconie.quizzes.infrastructure import models as m

from support import QuizzesTestCase


class Layers(LayerTests):
    package = "siliconie.quizzes"


class Attacks(AttackTests):
    packages = ["quizzes"]


class Base(QuizzesTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.asha = self.person("Asha")
        self.join(self.asha, self.school)
        q = lambda **x: self.call("questions.question.create", x, self.head, self.school)["id"]
        self.capital = q(kind="single", prompt="Capital?", options=["Dodoma", "Arusha"], key={"answer": "a"})
        self.sum = q(kind="number", prompt="2+2?", key={"answer": 4}, points=2)
        self.essay = q(kind="written", prompt="Why?", points=5)

    def quiz(self, **more):
        q = self.call("quizzes.quiz.create", {"title": "Week 1", "items": [self.capital, self.sum], **more},
                      self.head, self.school)
        self.call("quizzes.quiz.open", {"id": q["id"]}, self.head, self.school)
        return q

    def me(self, op, data, who=None):
        return self.call(f"quizzes.{op}", data, who or self.asha, self.school, audience="member")


class Taking(Base):
    def test_an_exam_is_taken_handed_in_and_reviewed(self):
        q = self.quiz(pass_percent=50, shuffle=False)
        self.assertEqual([x["title"] for x in self.me("open", {})["items"]], ["Week 1"])
        a = self.me("start", {"id": q["id"]})
        self.assertEqual([i["prompt"] for i in a["items"]], ["Capital?", "2+2?"])
        self.assertNotIn("key", a["items"][0])
        said = self.me("answer", {"id": a["id"], "question": self.capital, "answer": {"choice": "a"}})
        self.assertNotIn("correct", said)
        self.assertEqual(self.me("start", {"id": q["id"]})["id"], a["id"])
        done = self.me("submit", {"id": a["id"]})
        self.assertEqual((done["status"], done["score"], done["possible"], done["percent"], done["passed"]),
                         ("marked", "1.00", "3.00", "33.3", False))
        review = self.me("review", {"id": a["id"]})
        self.assertEqual([(i["correct"], i["points"]) for i in review["items"]], [(True, "1.00"), (False, "0.00")])
        self.assertEqual(review["items"][1]["key"], {"answer": "4", "tolerance": "0"})
        with self.assertRaises(Conflict) as err:
            self.me("start", {"id": q["id"]})
        self.assertEqual(err.exception.code, "no_tries_left")
        with self.assertRaises(Conflict) as err:
            self.call("quizzes.quiz.update", {"id": q["id"], "items": [self.capital]}, self.head, self.school)
        self.assertEqual(err.exception.code, "quiz_has_attempts")
        with self.assertRaises(Conflict):
            self.call("questions.question.remove", {"id": self.sum}, self.head, self.school)
        stats = self.call("quizzes.quiz.insights", {"id": q["id"]}, self.head, self.school)
        self.assertEqual((stats["attempts"], stats["average_percent"], stats["pass_rate"]), (1, "33.3", "0.0"))
        self.assertEqual(stats["hardest"][0]["prompt"], "2+2?")
        self.assertEqual(stats["best"][0]["name"], "Asha")

    def test_practice_tells_at_once_and_written_answers_wait_for_a_marker(self):
        q = self.quiz(mode="practice", items=[self.capital, {"question": self.essay, "points": 4}])
        a = self.me("start", {"id": q["id"]})
        said = self.me("answer", {"id": a["id"], "question": self.capital, "answer": {"choice": "b"}})
        self.assertEqual((said["correct"], said["points"], said["key"]), (False, "0.00", {"answer": "a"}))
        self.me("answer", {"id": a["id"], "question": self.essay, "answer": {"text": "Because"}})
        done = self.me("submit", {"id": a["id"]})
        self.assertEqual((done["status"], done["percent"]), ("submitted", None))
        waiting = self.call("quizzes.waiting", {"id": q["id"]}, self.head, self.school)["items"]
        self.assertEqual(waiting[0]["answer"], {"text": "Because"})
        with self.assertRaises(Invalid) as err:
            self.call("quizzes.response.mark", {"attempt": a["id"], "question": self.essay, "points": 5}, self.head,
                      self.school)
        self.assertEqual(err.exception.fields, {"points": "out_of_range"})
        marked = self.call("quizzes.response.mark", {"attempt": a["id"], "question": self.essay, "points": 3,
                                                     "comment": "Say more"}, self.head, self.school)
        self.assertEqual((marked["status"], marked["percent"]), ("marked", "60.0"))
        self.assertNotEqual(self.me("start", {"id": q["id"]})["id"], a["id"])

    def test_time_runs_out_and_the_attempt_is_handed_in(self):
        q = self.quiz(minutes=10)
        a = self.me("start", {"id": q["id"]})
        self.assertGreater(a["seconds_left"], 590)
        self.me("answer", {"id": a["id"], "question": self.capital, "answer": {"choice": "a"}})
        m.Attempt.objects.filter(id=a["id"]).update(deadline=timezone.now() - timedelta(seconds=1))
        with system_context(self.id_of(self.school)) as ctx:
            self.assertEqual(taking.expire_due(ctx, a["id"]), "submitted")
        gone = self.me("attempt", {"id": a["id"]})
        self.assertEqual((gone["status"], gone["ran_out"], gone["score"]), ("marked", True, "1.00"))
        with self.assertRaises(Conflict) as err:
            self.me("answer", {"id": a["id"], "question": self.sum, "answer": {"number": 4}})
        self.assertEqual(err.exception.code, "attempt_submitted")

    def test_a_pool_draws_each_attempt_and_strangers_see_nothing(self):
        pool = self.call("questions.pool.set", {"name": "All", "everything": True}, self.head, self.school)
        q = self.call("quizzes.quiz.create", {"title": "Drawn", "pool": pool["id"], "draw": 2, "tries": 0},
                      self.head, self.school)
        with self.assertRaises(NotFound):
            self.me("start", {"id": q["id"]})
        self.call("quizzes.quiz.open", {"id": q["id"]}, self.head, self.school)
        a = self.me("start", {"id": q["id"]})
        self.assertEqual(len(a["items"]), 2)
        with self.assertRaises(Conflict):
            self.call("questions.pool.remove", {"id": pool["id"]}, self.head, self.school)
        stranger = self.person("Stranger")
        self.assertEqual(self.me("open", {}, stranger)["items"], [])
        with self.assertRaises(NotFound):
            self.me("start", {"id": q["id"]}, stranger)
        with self.assertRaises(NotFound):
            self.me("attempt", {"id": a["id"]}, stranger)
