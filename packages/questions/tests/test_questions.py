from decimal import Decimal

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, registry
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.questions.interface import api as questions

from support import QuestionsTestCase


class Layers(LayerTests):
    package = "siliconie.questions"


class Attacks(AttackTests):
    packages = ["questions"]


class Base(QuestionsTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")

    def make(self, kind, prompt="Q?", **more):
        return self.call("questions.question.create", {"kind": kind, "prompt": prompt, **more}, self.head, self.school)

    def tried(self, q, response):
        return self.call("questions.question.try", {"id": q["id"], "response": response}, self.head, self.school)


class Marking(Base):
    def test_every_kind_is_marked(self):
        single = self.make("single", options=["Dodoma", "Arusha", "Mwanza"], key={"answer": "a"}, points=2)
        self.assertEqual([o["id"] for o in single["options"]], ["a", "b", "c"])
        self.assertEqual(self.tried(single, {"choice": "a"})["points"], "2.00")
        self.assertEqual(self.tried(single, {"choice": "b"})["correct"], False)
        self.assertEqual(self.tried(single, {})["answered"], False)

        multi = self.make("multiple", options=["2", "3", "4", "5"], key={"answers": ["a", "b", "d"], "partial": True},
                          points=3)
        self.assertEqual(self.tried(multi, {"choices": ["a", "b", "d"]})["points"], "3.00")
        self.assertEqual(self.tried(multi, {"choices": ["a", "b", "c"]})["points"], "1.00")
        self.assertEqual(self.tried(multi, {"choices": ["c"]})["points"], "0.00")

        tf = self.make("true_false", key={"answer": False})
        self.assertTrue(self.tried(tf, {"answer": False})["correct"])

        short = self.make("short", key={"accept": ["Kilimanjaro", "Mount Kilimanjaro"]})
        self.assertTrue(self.tried(short, {"text": "  mount   kilimanjaro! "})["correct"])
        self.assertFalse(self.tried(short, {"text": "Meru"})["correct"])

        num = self.make("number", key={"answer": "3.14", "tolerance": "0.01"})
        self.assertTrue(self.tried(num, {"number": "3.15"})["correct"])
        self.assertFalse(self.tried(num, {"number": "3.2"})["correct"])
        self.assertFalse(self.tried(num, {"number": "pi"})["correct"])

        order = self.make("order", options=["One", "Two", "Three", "Four"], key={"partial": True}, points=4)
        self.assertEqual(order["key"]["order"], ["a", "b", "c", "d"])
        self.assertEqual(self.tried(order, {"order": ["a", "b", "d", "c"]})["points"], "2.00")

        match = self.make("match", options=[{"id": "tz", "label": "Tanzania", "side": "left"},
                                            {"id": "ke", "label": "Kenya", "side": "left"},
                                            {"id": "dod", "label": "Dodoma", "side": "right"},
                                            {"id": "nbo", "label": "Nairobi", "side": "right"}],
                          key={"pairs": {"tz": "dod", "ke": "nbo"}})
        self.assertTrue(self.tried(match, {"pairs": {"tz": "dod", "ke": "nbo"}})["correct"])
        self.assertEqual(self.tried(match, {"pairs": {"tz": "nbo", "ke": "nbo"}})["points"], "0.00")

        essay = self.make("written", key={"guide": "Mentions rainfall"})
        self.assertEqual(self.tried(essay, {"text": "Because it rains"}),
                         {"answered": True, "correct": None, "points": None, "needs_marking": True})

        shown = questions.shown(single["id"])
        self.assertNotIn("key", shown)
        self.assertNotIn("explanation", shown)
        self.assertEqual(questions.check(single["id"], {"choice": "a"}, Decimal(5))["points"], Decimal("5.00"))

    def test_bad_keys_are_refused(self):
        for kind, more, field, code in (
                ("single", {"options": ["A", "B"], "key": {"answer": "z"}}, "key", "answer_not_an_option"),
                ("single", {"options": ["A"], "key": {"answer": "a"}}, "options", "invalid_options"),
                ("true_false", {"key": {"answer": "yes"}}, "key", "answer_true_or_false"),
                ("order", {"options": ["A", "B"], "key": {"order": ["a"]}}, "key", "order_every_option"),
                ("riddle", {}, "kind", "invalid_question_kind")):
            with self.assertRaises(Invalid) as err:
                self.make(kind, **more)
            self.assertEqual(err.exception.fields, {field: code}, kind)
        with self.assertRaises(Invalid) as err:
            self.make("true_false", key={"answer": True}, difficulty=7)
        self.assertEqual(err.exception.fields, {"difficulty": "difficulty_one_to_five"})


class Pools(Base):
    def test_pools_draw_across_difficulties_and_skip_archived(self):
        made = [self.make("true_false", f"Q{i}", key={"answer": True}, difficulty=1 + i % 3, tags=["Maths"])
                for i in range(9)]
        self.make("true_false", "Other", key={"answer": True}, tags=["history"])
        pool = self.call("questions.pool.set", {"name": "Maths", "tags": ["maths"]}, self.head, self.school)
        self.assertEqual(pool["size"], 9)
        drawn = [questions.question(q)["difficulty"] for q in questions.draw(pool["id"], 3, seed=1)]
        self.assertEqual(sorted(drawn), [1, 2, 3])
        self.assertEqual(questions.draw(pool["id"], 3, seed=7), questions.draw(pool["id"], 3, seed=7))
        self.call("questions.question.archive", {"id": made[0]["id"]}, self.head, self.school)
        self.assertEqual(self.call("questions.pool.draw", {"id": pool["id"], "count": 50}, self.head,
                                   self.school)["size"], 8)
        listed = self.call("questions.question.list", {"tag": "maths"}, self.head, self.school)
        self.assertEqual(listed["total"], 8)
        chosen = self.call("questions.pool.set", {"name": "Hard", "questions": [made[2]["id"], made[5]["id"]],
                                                  "lowest": 3}, self.head, self.school)
        self.assertEqual(chosen["size"], 2)
        with self.assertRaises(Invalid) as err:
            self.call("questions.pool.set", {"name": "Empty"}, self.head, self.school)
        self.assertEqual(err.exception.fields, {"questions": "pool_needs_questions_or_tags"})
        boss, other = self.owner("Other school")
        with self.assertRaises(NotFound):
            self.call("questions.question.show", {"id": made[1]["id"]}, boss, other)
        with self.assertRaises(Forbidden):
            self.call("questions.question.list", {}, self.person("Pupil"), self.school)

    def test_a_question_in_use_is_kept(self):
        q = self.make("true_false", key={"answer": True})
        held = {q["id"]}

        class Holds(questions.Uses):
            def question_used(self, question):
                return str(question) in held

        with registry.use("questions.uses", Holds()):
            with self.assertRaises(Conflict) as err:
                self.call("questions.question.remove", {"id": q["id"]}, self.head, self.school)
            self.assertEqual(err.exception.code, "question_in_use")
            self.call("questions.question.archive", {"id": q["id"]}, self.head, self.school)
        self.call("questions.question.remove", {"id": q["id"]}, self.head, self.school)
