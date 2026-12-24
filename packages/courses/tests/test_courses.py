from siliconie.kernel import Conflict, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import CoursesTestCase


class Layers(LayerTests):
    package = "siliconie.courses"


class Attacks(AttackTests):
    packages = ["courses"]


class Learning(CoursesTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.asha = self.person("Asha")
        self.join(self.asha, self.school)
        q = self.call("questions.question.create", {"kind": "true_false", "prompt": "Water is wet?",
                                                    "key": {"answer": True}}, self.head, self.school)["id"]
        self.question = q
        self.quiz = self.call("quizzes.quiz.create", {"title": "Check", "items": [q], "pass_percent": 100,
                                                      "tries": 0}, self.head, self.school)
        self.call("quizzes.quiz.open", {"id": self.quiz["id"]}, self.head, self.school)
        c = self.call("courses.course.set", {"title": "Science 101"}, self.head, self.school)
        u = self.call("courses.unit.set", {"course": c["id"], "title": "Water"}, self.head, self.school)
        unit = u["units"][0]["id"]
        add = lambda **x: self.call("courses.lesson.set", {"unit": unit, **x}, self.head, self.school)
        self.read = add(title="Read", body="Water is wet.", minutes=5)
        self.watch = add(title="Watch", kind="video", video="https://example.org/v.mp4", minutes=3)
        self.check = add(title="Check", kind="quiz", quiz=self.quiz["id"])
        self.course = c

    def me(self, op, data):
        return self.call(f"courses.{op}", data, self.asha, self.school, audience="member")

    def test_a_course_is_worked_through_in_order_and_completed(self):
        self.assertEqual(self.me("catalog", {})["items"], [])
        self.call("courses.course.publish", {"id": self.course["id"]}, self.head, self.school)
        self.assertEqual([c["minutes"] for c in self.me("catalog", {})["items"]], [8])
        out = self.me("enrol", {"id": self.course["id"]})
        self.assertEqual([x["state"] for x in out["units"][0]["lessons"]], ["open", "locked", "locked"])
        with self.assertRaises(Conflict) as err:
            self.me("lesson", {"id": self.watch["id"]})
        self.assertEqual(err.exception.code, "lesson_locked")
        self.assertEqual(self.me("lesson", {"id": self.read["id"]})["body"], "Water is wet.")
        self.me("done", {"id": self.read["id"]})
        out = self.me("done", {"id": self.watch["id"]})
        self.assertEqual(out["progress"]["percent"], 67)
        with self.assertRaises(Conflict) as err:
            self.me("done", {"id": self.check["id"]})
        self.assertEqual(err.exception.code, "pass_the_quiz_first")
        a = self.call("quizzes.start", {"id": self.quiz["id"]}, self.asha, self.school, audience="member")
        self.call("quizzes.answer", {"id": a["id"], "question": self.question, "answer": {"answer": True}},
                  self.asha, self.school, audience="member")
        self.call("quizzes.submit", {"id": a["id"]}, self.asha, self.school, audience="member")
        out = self.me("outline", {"id": self.course["id"]})
        self.assertEqual((out["progress"]["status"], out["progress"]["percent"]), ("complete", 100))
        self.assertTrue(Notification.objects.filter(recipient_id=self.asha.id, title="You finished Science 101")
                        .exists())
        xp = self.call("achievements.mine", {}, self.asha, self.school, audience="member")
        self.assertEqual(xp["xp"], 5 + 5 + 5 + 10 + 50)
        people = self.call("courses.learners", {"id": self.course["id"]}, self.head, self.school)["items"]
        self.assertEqual([(p["name"], p["status"]) for p in people], [("Asha", "complete")])
        with self.assertRaises(Conflict):
            self.call("courses.course.remove", {"id": self.course["id"]}, self.head, self.school)

    def test_drafts_and_strangers_and_any_order(self):
        with self.assertRaises(NotFound):
            self.me("enrol", {"id": self.course["id"]})
        self.call("courses.course.set", {"id": self.course["id"], "in_order": False}, self.head, self.school)
        self.call("courses.course.publish", {"id": self.course["id"]}, self.head, self.school)
        out = self.me("enrol", {"id": self.course["id"]})
        self.assertEqual([x["state"] for x in out["units"][0]["lessons"]], ["open", "open", "open"])
        self.call("courses.lesson.set", {"id": self.check["id"], "position": 0}, self.head, self.school)
        out = self.me("outline", {"id": self.course["id"]})
        self.assertEqual([x["title"] for x in out["units"][0]["lessons"]], ["Check", "Read", "Watch"])
        stranger = self.person("Stranger")
        with self.assertRaises(NotFound):
            self.call("courses.enrol", {"id": self.course["id"]}, stranger, self.school, audience="member")
        with self.assertRaises(NotFound):
            self.call("courses.outline", {"id": self.course["id"]}, stranger, self.school, audience="member")
        self.me("leave", {"id": self.course["id"]})
        self.assertEqual(self.me("mine", {})["items"][0]["progress"]["status"], "left")
