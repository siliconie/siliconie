from siliconie.kernel import Conflict, Forbidden

from test_forms import DRAFT
from support import FormTestCase


class ApplicationForms(FormTestCase):
    """A template that needs approval asks its builder to answer a form; staff see the answers."""

    def setUp(self):
        super().setUp()
        self.boss, self.boss_token, self.org = self.owner()
        form = self.as_boss("form.form.create", {"title": "Apply"})
        self.as_boss("form.form.save", {"id": form["id"], "revision": 0, **DRAFT})
        self.as_boss("form.form.update", {"id": form["id"], "audience": "signed_in", "one_per_person": True,
                                          "editable": True})
        self.form = self.as_boss("form.form.publish", {"id": form["id"]})
        self.as_system("container.template.define", {"code": "shop", "name": "Shop", "kind": "organisation"})
        self.as_system("container.template.update", {"code": "shop", "needs_approval": True, "requirements": {
            "form.application": {"form": self.form["id"]}}})
        self.p, self.token = self.person("Asha")

    def as_boss(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"])

    def answer(self, answers):
        return self.call("form.fill.submit", {"id": self.form["id"], "version": self.form["version"],
                                              "answers": answers}, token=self.token, container=self.org["id"])

    def test_the_answers_go_with_the_build_and_change_when_it_is_sent_back(self):
        shown = self.call("container.template.show", {"code": "shop"}, token=self.token)
        self.assertEqual(shown["asks"], {"form.application": {"form": self.form["id"], "title": "Apply",
                                                              "container": self.org["id"]}})
        self.assertEqual(shown["problems"], ["application_unanswered"])
        with self.assertRaises(Forbidden) as caught:
            self.call("container.template.build", {"code": "shop", "name": "Duka"}, token=self.token)
        self.assertEqual(caught.exception.code, "application_unanswered")
        self.answer({"name": "Asha", "drink": "tea", "sugar": 2, "happy": True})
        out = self.call("container.template.build", {"code": "shop", "name": "Duka"}, token=self.token)
        self.assertEqual(out["status"], "pending")
        seen = self.as_system("container.build.show", {"id": out["build"]})
        lines = {line["question"]: line["value"] for line in seen["evidence"][0]["lines"]}
        self.assertEqual(lines, {"name": "Asha", "drink": "Tea", "sugar": "2", "happy": "yes", "stars": ""})
        self.as_system("container.build.return", {"id": out["build"], "note": "Your full name, please."})
        self.answer({"name": "Asha Juma", "drink": "coffee", "happy": False})
        self.call("container.build.resubmit", {"id": out["build"]}, token=self.token)
        seen = self.as_system("container.build.show", {"id": out["build"]})
        lines = {line["question"]: line["value"] for line in seen["evidence"][0]["lines"]}
        self.assertEqual((lines["name"], "sugar" in lines), ("Asha Juma", False))  # sugar is asked only with tea
        done = self.as_system("container.build.approve", {"id": out["build"], "note": "Karibu."})
        self.assertEqual(done["status"], "built")

    def test_a_template_naming_a_missing_form_cannot_be_built(self):
        self.as_system("container.template.update", {"code": "shop", "requirements": {
            "form.application": {"form": "not-a-form"}}})
        with self.assertRaises(Conflict) as caught:
            self.call("container.template.build", {"code": "shop"}, token=self.token)
        self.assertEqual(caught.exception.code, "application_form_missing")
