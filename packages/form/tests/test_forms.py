from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotEntitled, NotFound, Unauthenticated
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.form.domain import insights, questions
from siliconie.form.domain.entities import Response
from siliconie.form.domain.errors import Rejected
from support import FormTestCase

CHOICES = [{"id": "tea", "label": "Tea"}, {"id": "coffee", "label": "Coffee"}]
DRAFT = {
    "sections": [{"id": "about", "title": "About you"}],
    "questions": [
        {"id": "name", "type": "short_text", "label": "Your name", "required": True, "section": "about"},
        {"id": "drink", "type": "single_choice", "label": "Tea or coffee?", "config": {"choices": CHOICES}},
        {"id": "sugar", "type": "number", "label": "Spoons of sugar", "config": {"min": 0, "max": 5, "whole": True},
         "show_if": {"question": "drink", "in": ["tea"]}},
        {"id": "happy", "type": "yes_no", "label": "Happy?"},
        {"id": "stars", "type": "rating", "label": "Stars", "config": {"scale": 5}},
    ],
}


class Drafts(FormTestCase):
    def test_a_draft_names_every_problem_at_once(self):
        with self.assertRaises(Rejected) as caught:
            questions.clean_draft([], [
                {"id": "a", "type": "nope", "label": "A"},
                {"id": "b", "type": "single_choice", "label": "B", "config": {"choices": []}},
                {"id": "c", "type": "short_text", "label": ""},
                {"id": "d", "type": "short_text", "label": "D", "show_if": {"question": "later", "in": ["x"]}},
                {"id": "e", "type": "short_text", "label": "E", "show_if": {"question": "c", "in": ["x"]}},
                {"id": "a", "type": "short_text", "label": "Again"},
            ])
        self.assertEqual(caught.exception.fields, {
            "questions.a": "question_id_invalid", "questions.b": "choices_required",
            "questions.c": "question_label_required", "questions.d": "show_if_not_before",
            "questions.e": "show_if_not_a_choice"})

    def test_a_condition_must_name_an_offered_answer(self):
        with self.assertRaises(Rejected) as caught:
            questions.clean_draft([], [DRAFT["questions"][1],
                                       {"id": "x", "type": "short_text", "label": "X",
                                        "show_if": {"question": "drink", "in": ["milk"]}}])
        self.assertEqual(caught.exception.fields, {"questions.x": "show_if_value_unknown"})

    def test_answers_are_checked_against_the_questions(self):
        qs = questions.questions_of(questions.clean_draft(DRAFT["sections"], DRAFT["questions"])[1])
        with self.assertRaises(Rejected) as caught:
            questions.check_answers(qs, {"drink": "milk", "stars": 9, "other": "x"})
        self.assertEqual(caught.exception.fields, {"answers.name": "answer_required",
                                                   "answers.drink": "answer_choice_expected",
                                                   "answers.stars": "answer_rating_out_of_range",
                                                   "answers.other": "not_a_question"})
        kept = questions.check_answers(qs, {"name": "Asha", "drink": "coffee", "sugar": 2, "happy": True})
        self.assertNotIn("sugar", kept)  # hidden: only asked of tea drinkers
        self.assertEqual(kept["name"], "Asha")


class Insights(FormTestCase):
    def test_summary_crosstab_breakdown_and_export(self):
        qs = questions.questions_of(questions.clean_draft(DRAFT["sections"], DRAFT["questions"])[1])
        now = timezone.now()
        rows = [Response(id=i, form_id=None, version=1, respondent_id=None, answers=a, submitted_at=now)
                for i, a in enumerate([{"name": "=cmd", "drink": "tea", "sugar": 2, "happy": True, "stars": 5},
                                       {"name": "B", "drink": "tea", "sugar": 4, "happy": False, "stars": 3},
                                       {"name": "C", "drink": "coffee", "happy": True, "stars": 4}])]
        summary = insights.summarise(qs, rows)
        self.assertEqual(summary["summary"]["total"], 3)
        table = insights.crosstab(qs, rows, "drink", "happy")
        self.assertTrue(table)
        by = insights.breakdown(qs, rows, "drink", "sugar")
        self.assertTrue(by)
        with self.assertRaises(Rejected):
            insights.crosstab(qs, rows, "name", "happy")
        header, body = insights.export_table(qs, rows)
        body = list(body)
        self.assertEqual(len(body), 3)
        self.assertNotIn("=cmd", [c for row in body for c in row])  # spreadsheet formulas are defused


class Forms(FormTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.boss_token, self.org = self.owner()
        self.call("container.update", {"visibility": "public"}, token=self.boss_token, container=self.org["id"],
                  audience="manage")
        self.p, self.token = self.person("Asha")
        self.call("container.join", token=self.token, container=self.org["id"])

    def as_boss(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"])

    def published(self, **settings):
        form = self.as_boss("form.form.create", {"title": "Breakfast"})
        self.as_boss("form.form.save", {"id": form["id"], "revision": 0, **DRAFT})
        if settings:
            self.as_boss("form.form.update", {"id": form["id"], **settings})
        return self.as_boss("form.form.publish", {"id": form["id"]})

    def answer(self, form, answers, token=None, version=None):
        return self.call("form.fill.submit", {"id": form["id"], "version": version or form["version"],
                                              "answers": answers}, token=token, container=self.org["id"])

    def test_make_save_publish_and_list(self):
        form = self.as_boss("form.form.create", {"title": "Breakfast"})
        self.assertEqual((form["status"], form["revision"]), ("draft", 0))
        self.assertIn("manage", form["actions"])
        saved = self.as_boss("form.form.save", {"id": form["id"], "revision": 0, **DRAFT})
        self.assertEqual(saved["revision"], 1)
        with self.assertRaises(Conflict) as caught:
            self.as_boss("form.form.save", {"id": form["id"], "revision": 0, **DRAFT})
        self.assertEqual(caught.exception.code, "stale_revision")
        with self.assertRaises(Invalid) as caught:
            self.as_boss("form.form.save", {"id": form["id"], "revision": 1, "sections": [],
                                            "questions": [{"id": "x", "type": "rating", "label": "X",
                                                           "config": {"scale": 20}}]})
        self.assertEqual(caught.exception.fields, {"questions.x": "scale_out_of_range"})
        out = self.as_boss("form.form.publish", {"id": form["id"]})
        self.assertEqual((out["status"], out["version"]), ("published", 1))
        listed = self.as_boss("form.form.list")
        self.assertEqual([f["id"] for f in listed["items"]], [form["id"]])

    def test_publishing_unchanged_questions_keeps_the_version(self):
        form = self.published()
        self.as_boss("form.form.close", {"id": form["id"]})
        again = self.as_boss("form.form.publish", {"id": form["id"]})
        self.assertEqual(again["version"], 1)
        self.as_boss("form.form.save", {"id": form["id"], "revision": again["revision"], "sections": [],
                                        "questions": DRAFT["questions"][1:2]})
        self.assertEqual(self.as_boss("form.form.publish", {"id": form["id"]})["version"], 2)
        versions = self.as_boss("form.form.versions", {"id": form["id"]})["items"]
        self.assertEqual([v["number"] for v in versions], [2, 1])

    def test_an_empty_form_cannot_be_published(self):
        form = self.as_boss("form.form.create", {"title": "Empty"})
        with self.assertRaises(Invalid) as caught:
            self.as_boss("form.form.publish", {"id": form["id"]})
        self.assertEqual(caught.exception.fields, {"questions": "no_questions"})

    def test_members_only_see_and_change_their_own_forms(self):
        mine = self.call("form.form.create", {"title": "Mine"}, token=self.token, container=self.org["id"])
        theirs = self.as_boss("form.form.create", {"title": "Theirs"})
        listed = self.call("form.form.list", token=self.token, container=self.org["id"])
        self.assertEqual([f["id"] for f in listed["items"]], [mine["id"]])
        with self.assertRaises(Forbidden):
            self.call("form.form.show", {"id": theirs["id"]}, token=self.token, container=self.org["id"])
        with self.assertRaises(Forbidden):
            self.call("form.form.update", {"id": theirs["id"], "title": "Mine now"}, token=self.token,
                      container=self.org["id"])
        both = self.as_boss("form.form.list")
        self.assertEqual({f["id"] for f in both["items"]}, {mine["id"], theirs["id"]})

    def test_signed_in_answers_and_insights(self):
        form = self.published()
        opened = self.call("form.fill.open", {"id": form["id"]}, token=self.token, container=self.org["id"])
        self.assertEqual((opened["taking"], opened["version"]), (True, 1))
        self.assertNotIn("responses", opened)
        with self.assertRaises(Unauthenticated):
            self.answer(form, {"name": "Nobody"})
        self.answer(form, {"name": "Asha", "drink": "tea", "sugar": 1, "happy": True, "stars": 4}, self.token)
        with self.assertRaises(Invalid) as caught:
            self.answer(form, {"drink": "tea"}, self.token)
        self.assertEqual(caught.exception.fields, {"answers.name": "answer_required"})
        self.assertEqual(self.as_boss("form.form.show", {"id": form["id"]})["responses"], 1)
        listed = self.as_boss("form.response.list", {"id": form["id"]})
        self.assertEqual(listed["items"][0]["respondent"], str(self.p.id))
        summary = self.as_boss("form.insights", {"id": form["id"]})
        self.assertEqual(summary["summary"]["total"], 1)
        exported = self.as_boss("form.export", {"id": form["id"]})
        self.assertEqual(len(exported["rows"]), 1)
        with self.assertRaises(Forbidden):
            self.call("form.insights", {"id": form["id"]}, token=self.token, container=self.org["id"])

    def test_anonymous_answers_need_a_public_form(self):
        form = self.published()
        with self.assertRaises(Unauthenticated):
            self.call("form.fill.open", {"id": form["id"]}, container=self.org["id"])
        self.as_boss("form.form.update", {"id": form["id"], "audience": "public"})
        out = self.answer(form, {"name": "Someone"})
        self.assertTrue(out["id"])
        listed = self.as_boss("form.response.list", {"id": form["id"]})
        self.assertIsNone(listed["items"][0]["respondent"])

    def test_members_audience(self):
        form = self.published(audience="members")
        stranger, stranger_token = self.person("Stranger")
        with self.assertRaises(Forbidden) as caught:
            self.answer(form, {"name": "S"}, stranger_token)
        self.assertEqual(caught.exception.code, "members_only")
        self.answer(form, {"name": "Asha"}, self.token)

    def test_one_answer_each_and_changing_it(self):
        with self.assertRaises(Invalid) as caught:
            self.published(audience="public", one_per_person=True)
        self.assertEqual(caught.exception.fields, {"one_per_person": "needs_signed_in_answers"})
        form = self.published(one_per_person=True)
        self.answer(form, {"name": "Asha"}, self.token)
        with self.assertRaises(Conflict) as caught:
            self.answer(form, {"name": "Asha again"}, self.token)
        self.assertEqual(caught.exception.code, "already_answered")
        opened = self.call("form.fill.open", {"id": form["id"]}, token=self.token, container=self.org["id"])
        self.assertEqual((opened["taking"], opened["reason"]), (False, "already_answered"))
        self.as_boss("form.form.update", {"id": form["id"], "editable": True})
        opened = self.call("form.fill.open", {"id": form["id"]}, token=self.token, container=self.org["id"])
        self.assertEqual(opened["earlier"]["answers"], {"name": "Asha"})
        self.answer(form, {"name": "Asha B"}, self.token)
        listed = self.as_boss("form.response.list", {"id": form["id"]})
        self.assertEqual([r["answers"]["name"] for r in listed["items"]], ["Asha B"])

    def test_closing_limits_and_stale_versions(self):
        form = self.published(max_responses=1)
        self.answer(form, {"name": "One"}, self.token)
        with self.assertRaises(Conflict) as caught:
            self.answer(form, {"name": "Two"}, self.token)
        self.assertEqual(caught.exception.code, "form_full")
        self.as_boss("form.form.update", {"id": form["id"], "clear": ["max_responses"],
                                          "closes_at": (timezone.now() - timedelta(minutes=1)).isoformat()})
        with self.assertRaises(Conflict) as caught:
            self.answer(form, {"name": "Two"}, self.token)
        self.assertEqual(caught.exception.code, "form_past_closing")
        self.as_boss("form.form.update", {"id": form["id"], "clear": ["closes_at"]})
        with self.assertRaises(Conflict) as caught:
            self.answer(form, {"name": "Two"}, self.token, version=7)
        self.assertEqual(caught.exception.code, "form_changed")
        self.as_boss("form.form.close", {"id": form["id"]})
        with self.assertRaises(Conflict) as caught:
            self.answer(form, {"name": "Two"}, self.token)
        self.assertEqual(caught.exception.code, "form_not_open")
        opened = self.call("form.fill.open", {"id": form["id"]}, token=self.token, container=self.org["id"])
        self.assertEqual((opened["taking"], opened["reason"]), (False, "form_not_open"))
        self.assertEqual(opened["reason_message"], "This form is not taking answers.")

    def test_deleting_an_answer_and_duplicating(self):
        form = self.published()
        out = self.answer(form, {"name": "Asha"}, self.token)
        self.as_boss("form.response.delete", {"id": form["id"], "response": out["id"]})
        self.assertEqual(self.as_boss("form.form.show", {"id": form["id"]})["responses"], 0)
        with self.assertRaises(NotFound):
            self.as_boss("form.response.delete", {"id": form["id"], "response": out["id"]})
        copy = self.as_boss("form.form.duplicate", {"id": form["id"], "title": "Copy"})
        self.assertEqual((copy["status"], copy["version"], copy["responses"]), ("draft", 0, 0))
        self.assertEqual(len(copy["questions"]), len(DRAFT["questions"]))

    def test_archived_forms_cannot_change(self):
        form = self.published()
        self.as_boss("form.form.archive", {"id": form["id"]})
        with self.assertRaises(Conflict) as caught:
            self.as_boss("form.form.update", {"id": form["id"], "title": "New"})
        self.assertEqual(caught.exception.code, "form_archived")
        self.assertEqual(self.as_boss("form.form.list")["items"], [])
        self.assertEqual(len(self.as_boss("form.form.list", {"status": "archived"})["items"]), 1)

    def test_forms_of_another_container_are_not_found(self):
        form = self.published()
        _other_boss, other_token, other = self.owner("Other")
        with self.assertRaises((NotFound, Forbidden)):
            self.call("form.form.show", {"id": form["id"]}, token=other_token, container=other["id"])
        with self.assertRaises(NotFound):
            self.call("form.fill.open", {"id": form["id"]}, token=other_token, container=other["id"])

    def test_entitlements_gate_forms(self):
        self.call("kernel.settings.set", {"key": "authority.entitlements.enforced", "value": True},
                  token=self.boss_token, container=self.org["id"], audience="manage")
        with self.assertRaises(NotEntitled):
            self.as_boss("form.form.create", {"title": "Breakfast"})
        from siliconie.authority.application import entitlements
        from siliconie.kernel import registry
        from siliconie.kernel.isolation import system_context

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                entitlements.put(ctx, self.org["id"], ["form"])
        registry.one("kernel.cache").clear()
        self.as_boss("form.form.create", {"title": "Breakfast"})

    def test_personal_data(self):
        form = self.published()
        self.answer(form, {"name": "Asha"}, self.token)
        found = self.call("kernel.personal_data.export", {"id": str(self.p.id)}, token=self.boss_token,
                          container=self.org["id"], audience="manage")
        self.assertEqual([a["answers"] for a in found["data"]["form.answers"]], [{"name": "Asha"}])
        self.call("kernel.personal_data.erase", {"id": str(self.p.id)}, token=self.boss_token,
                  container=self.org["id"], audience="manage")
        self.assertEqual(self.as_boss("form.form.show", {"id": form["id"]})["responses"], 0)


class FileAnswers(FormTestCase):
    as_boss = Forms.as_boss
    answer = Forms.answer

    """A file question: people upload files while answering, the answer holds their ids, readers get links."""

    def setUp(self):
        import io
        from contextlib import ExitStack

        from siliconie.kernel import plugin, registry
        from siliconie.storage.interface.providers import Provider, Stored

        @plugin("memory")
        class Memory(Provider):
            kept = {}

            def put(self, ctx, key, stream, content_type, max_bytes):
                self.kept[key] = stream.read()
                return Stored(len(self.kept[key]))

            def open(self, ctx, key):
                return io.BytesIO(self.kept[key])

            def size(self, ctx, key):
                return len(self.kept[key]) if key in self.kept else None

            def delete(self, ctx, key):
                self.kept.pop(key, None)

        super().setUp()
        self.boss, self.boss_token, self.org = self.owner()
        self.call("container.update", {"visibility": "public"}, token=self.boss_token,
                  container=self.org["id"], audience="manage")
        self.p, self.token = self.person("Asha")
        self.call("container.join", token=self.token, container=self.org["id"])
        self.memory = Memory()
        Memory.kept = {}
        stack = ExitStack()
        stack.enter_context(registry.use("storage.provider", self.memory))
        self.addCleanup(stack.close)
        form = self.as_boss("form.form.create", {"title": "Receipts"})
        self.as_boss("form.form.save", {"id": form["id"], "revision": 0, "sections": [], "questions": [
            {"id": "name", "type": "short_text", "label": "Name"},
            {"id": "receipt", "type": "file", "label": "Receipt", "required": True,
             "config": {"max_files": 2, "types": ["image/*", "application/pdf"], "max_mb": 1}}]})
        self.update = lambda **s: self.as_boss("form.form.update", {"id": form["id"], **s})
        self.update(one_per_person=True, editable=True)
        self.form = self.as_boss("form.form.publish", {"id": form["id"]})

    def run_jobs(self):
        """Run due jobs, such as storage removing a deleted file's bytes."""
        from siliconie.kernel import jobs

        with self.captureOnCommitCallbacks(execute=True):
            jobs.run_due(100)

    def upload(self, name="receipt.pdf", body=b"%PDF-1.7", kind="application/pdf", token=None):
        import io

        from siliconie.kernel import Upload
        from siliconie.storage.infrastructure.bridge import Links

        out = self.call("form.fill.upload", {"id": self.form["id"], "question": "receipt", "name": name,
                                             "size": len(body), "content_type": kind},
                        token=token or self.token, container=self.org["id"])
        token_part = out["upload"]["url"].rsplit("/", 1)[-1]
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(Links().receive(Upload("storage", token_part, io.BytesIO(body), len(body), kind)), 201)
        self.settle()
        return out["file"]["id"]

    def test_files_are_uploaded_answered_and_read(self):
        from siliconie.kernel import Download  # noqa: F401
        from siliconie.storage.infrastructure.bridge import Links

        fid = self.upload()
        self.answer(self.form, {"receipt": [fid]}, token=self.token)
        listed = self.as_boss("form.response.list", {"id": self.form["id"]})["items"]
        self.assertEqual(listed[0]["answers"], {"receipt": [fid]})
        self.assertEqual(listed[0]["files"][fid]["name"], "receipt.pdf")
        link = self.as_boss("form.response.file", {"id": self.form["id"], "response": listed[0]["id"], "file": fid})
        found = Links().send("storage", link["url"].rsplit("/", 1)[-1])
        self.assertEqual(found.stream.read(), b"%PDF-1.7")
        with self.assertRaises(Forbidden):  # only those who read the answers
            self.call("form.response.file", {"id": self.form["id"], "response": listed[0]["id"], "file": fid},
                      token=self.token, container=self.org["id"])
        opened = self.call("form.fill.open", {"id": self.form["id"]}, token=self.token, container=self.org["id"])
        self.assertEqual(opened["earlier"]["files"][fid]["name"], "receipt.pdf")

        # changing the answer drops the file it no longer holds; deleting the answer drops the rest
        second = self.upload(name="photo.png", body=b"\x89PNG", kind="image/png")
        self.answer(self.form, {"receipt": [second]}, token=self.token)
        self.run_jobs()
        self.assertEqual(len(self.memory.kept), 1)
        self.as_boss("form.response.delete", {"id": self.form["id"], "response": listed[0]["id"]})
        self.run_jobs()
        self.assertEqual(self.memory.kept, {})

    def test_a_file_question_has_sensible_settings(self):
        for config, code in [({"max_files": 11}, "max_files_out_of_range"), ({"max_mb": 0}, "max_mb_out_of_range"),
                             ({"types": ["pictures"]}, "file_types_invalid")]:
            with self.assertRaises(Rejected) as caught:
                questions.clean_draft([], [{"id": "f", "type": "file", "label": "F", "config": config}])
            self.assertEqual(caught.exception.fields, {"questions.f": code})
        _, [q] = questions.clean_draft([], [{"id": "f", "type": "file", "label": "F",
                                             "config": {"types": ["Image/*", "image/*"]}}])
        self.assertEqual(q["config"], {"max_files": 1, "max_mb": None, "types": ["image/*"]})

    def test_uploads_follow_the_question(self):
        for data, fields in [({"question": "name"}, {"question": "not_a_file_question"}),
                             ({"content_type": "text/html"}, {"content_type": "type_not_allowed"}),
                             ({"size": 2 * 1024 * 1024}, {"size": "too_large"})]:
            with self.assertRaises(Invalid) as caught:
                self.call("form.fill.upload", {"id": self.form["id"], "question": "receipt", "name": "x.pdf",
                                               "size": 10, "content_type": "application/pdf", **data},
                          token=self.token, container=self.org["id"])
            self.assertEqual(caught.exception.fields, fields)
        with self.assertRaises(NotFound):  # asked from another place than the form's
            self.call("form.fill.upload", {"id": self.form["id"], "question": "receipt", "name": "x.pdf",
                                           "size": 10}, token=self.token)

    def test_only_your_own_finished_uploads_can_be_answers(self):
        q, q_token = self.person("Juma")
        self.call("container.join", token=q_token, container=self.org["id"])
        theirs = self.upload(token=q_token)
        with self.assertRaises(Invalid) as caught:
            self.answer(self.form, {"receipt": [theirs]}, token=self.token)
        self.assertEqual(caught.exception.fields, {"answers.receipt": "answer_file_unknown"})
        pending = self.call("form.fill.upload", {"id": self.form["id"], "question": "receipt", "name": "x.pdf",
                                                 "size": 10, "content_type": "application/pdf"},
                            token=self.token, container=self.org["id"])
        with self.assertRaises(Invalid):
            self.answer(self.form, {"receipt": [pending["file"]["id"]]}, token=self.token)
        with self.assertRaises(Invalid) as caught:
            self.answer(self.form, {"receipt": [self.upload(), self.upload(), self.upload()]}, token=self.token)
        self.assertEqual(caught.exception.fields, {"answers.receipt": "answer_too_many_files"})
        with self.assertRaises(Invalid) as caught:
            self.answer(self.form, {"receipt": ["not-an-id"]}, token=self.token)
        self.assertEqual(caught.exception.fields, {"answers.receipt": "answer_files_expected"})


class FormAttacks(AttackTests):
    packages = ["form"]


class FormLayers(LayerTests):
    package = "siliconie.form"
