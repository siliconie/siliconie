from siliconie.kernel import Conflict, Forbidden, Invalid, plugin, registry
from siliconie.kernel.models import OutboxEvent, SettingValue

from siliconie.container.application.ports import TemplateRequirement
from siliconie.container.models import Container
from support import MANAGE, MEMBER, PLATFORM, ContainerTestCase


@plugin("paid_plan")
class PaidPlan(TemplateRequirement):
    key = "billing.subscription"
    paid: set = set()

    def check(self, ctx, template, options, parent):
        if ctx.actor.id not in self.paid:
            raise Forbidden("Subscribe first.", code="subscription_required")


class Application(TemplateRequirement):
    """Stands for an application form: it keeps which answer met the condition, and shows it to staff."""

    key = "form.application"
    answer = "first"

    def check(self, ctx, template, options, parent):
        pass

    def evidence(self, ctx, template, options, person):
        return {"answer": self.answer}

    def show(self, ctx, evidence):
        return [{"label": "Answer", "value": evidence["answer"]}]


class Templates(ContainerTestCase):
    def setUp(self):
        super().setUp()
        self.kind("school", "School", can_be_root=True, isolates=True)
        self.kind("department", "Department", parents=["school"])
        self.staff, self.staff_token = self.person("staff@example.com", "Staff")
        self.grant(self.staff, PLATFORM, self.root)
        self.p, self.token = self.person()
        self.grant(self.p, MEMBER, self.root)
        self.staff_call("container.template.define", {"code": "department", "name": "Department",
                                                      "kind": "department", "entitlements": ["learning"]})
        self.staff_call("container.template.define", {"code": "school", "name": "School", "kind": "school",
                                                      "settings": {"container.invitations.open": False}})
        self.staff_call("container.template.add_child", {"code": "school", "child": "department",
                                                         "name": "Science", "order": 1})
        self.staff_call("container.template.add_child", {"code": "school", "child": "department",
                                                         "name": "Arts", "order": 2})

    def staff_call(self, op, data=None):
        return self.call(op, data, token=self.staff_token, audience="platform")

    def test_building_makes_the_whole_tree(self):
        shown = self.call("container.template.show", {"code": "school"}, token=self.token)
        self.assertEqual(([c["name"] for c in shown["children"]], shown["problems"]), (["Science", "Arts"], []))
        out = self.call("container.template.build", {"code": "school", "name": "Mlimani"}, token=self.token)
        self.assertEqual(out["status"], "built")
        made = Container.objects.filter(path__contains=[out["container"]]).order_by("created_at")
        self.assertEqual([c.name for c in made], ["Mlimani", "Science", "Arts"])
        self.assertTrue(all(c.origin_type == "template" for c in made))
        self.assertFalse(SettingValue.objects.get(container_id=out["container"],
                                                  key="container.invitations.open").value)
        created = OutboxEvent.objects.filter(name="container.created", payload__template="department")
        self.assertEqual([e.payload["entitlements"] for e in created], [["learning"], ["learning"]])
        self.assertTrue(OutboxEvent.objects.filter(name="container.template.built").exists())
        mine = self.call("container.mine", token=self.token)
        self.assertEqual([m["container"]["name"] for m in mine["items"]], ["Mlimani"])

    def test_the_builder_sees_the_private_places_built_inside(self):
        for code in ("school", "department"):
            self.staff_call("container.template.update", {"code": code, "visibility": "private"})
        out = self.call("container.template.build", {"code": "school", "name": "Mlimani"}, token=self.token)
        top = out["container"]
        self.grant(self.p, MEMBER, Container.objects.get(id=top))  # as the owner role would, through authority
        self.assertTrue(all(c.visibility == "private" for c in Container.objects.filter(path__contains=[top])))
        inside = self.call("container.children", {}, token=self.token, container=top)
        self.assertEqual(sorted(c["name"] for c in inside["items"]), ["Arts", "Science"])
        below = self.call("container.descendants", {}, token=self.token, container=top)
        self.assertEqual(len(below["items"]), 2)
        # Allowed to read here but belonging to none of it shows none of them.
        other, other_token = self.person("other@example.com", "Other")
        self.grant(other, MEMBER, Container.objects.get(id=top))
        self.assertEqual(self.call("container.children", {}, token=other_token, container=top)["items"], [])
        self.assertEqual(self.call("container.descendants", {}, token=other_token, container=top)["items"], [])

    def test_loops_and_bad_placements_are_refused(self):
        with self.assertRaises(Conflict) as caught:
            self.staff_call("container.template.add_child", {"code": "department", "child": "school"})
        self.assertEqual(caught.exception.code, "template_loop")
        # A department cannot stand on its own.
        shown = self.call("container.template.show", {"code": "department"}, token=self.token)
        self.assertEqual(shown["problems"], ["template_not_alone"])
        self.assertEqual(shown["reasons"][0]["code"], "template_not_alone")
        self.assertIn("inside another place", shown["reasons"][0]["message"])

    def test_a_part_must_fit_inside_its_template(self):
        self.kind("club", "Club", parents=["department"])
        self.staff_call("container.template.define", {"code": "club", "name": "Club", "kind": "club"})
        # A club sits in a department, not straight in a school.
        with self.assertRaises(Conflict) as caught:
            self.staff_call("container.template.add_child", {"code": "school", "child": "club"})
        self.assertEqual(caught.exception.code, "template_not_here")
        # Parts nest: a club in the department, built three levels deep.
        self.staff_call("container.template.add_child", {"code": "department", "child": "club", "name": "Chess"})
        out = self.call("container.template.build", {"code": "school", "name": "Mlimani"}, token=self.token)
        made = Container.objects.filter(path__contains=[out["container"]]).order_by("created_at")
        self.assertEqual([c.name for c in made], ["Mlimani", "Science", "Chess", "Arts", "Chess"])

    def test_a_part_can_also_stand_on_its_own(self):
        # A department needs a school above it, so its template cannot be built alone...
        shown = self.call("container.template.show", {"code": "department"}, token=self.token)
        self.assertEqual(shown["problems"], ["template_not_alone"])
        # ...until staff say it may stand on its own; it stays a part of the school all the same.
        self.staff_call("container.template.update", {"code": "department", "standalone": True})
        out = self.call("container.template.build", {"code": "department", "name": "Lab"}, token=self.token)
        top = Container.objects.get(id=out["container"])
        self.assertEqual((top.kind, top.parent_id), ("department", None))
        school = self.call("container.template.build", {"code": "school", "name": "Mlimani"}, token=self.token)
        self.assertEqual(Container.objects.filter(path__contains=[school["container"]]).count(), 3)

    def test_the_author_decides_where_a_template_goes(self):
        made = self.staff_call("container.template.define", {"code": "club", "name": "Club", "kind": "department",
                                                             "standalone": True, "inside": "nowhere"})
        self.assertEqual((made["standalone"], made["inside"], made["parents"]), (True, "nowhere", []))
        # only on its own: never a part
        with self.assertRaises(Conflict) as caught:
            self.staff_call("container.template.add_child", {"code": "school", "child": "club"})
        self.assertEqual(caught.exception.code, "template_only_alone")
        # inside any place, whatever its kind would say: a department inside a department
        self.staff_call("container.template.update", {"code": "club", "inside": "anywhere"})
        self.staff_call("container.template.add_child", {"code": "department", "child": "club"})
        # inside chosen kinds only
        self.staff_call("container.template.update", {"code": "club", "inside": "kinds", "parents": ["school"]})
        shown = self.call("container.template.show", {"code": "school"}, token=self.token)
        self.assertEqual(shown["problems"], ["template_not_here"])  # it is still a part of the department
        with self.assertRaises(Invalid) as caught:
            self.staff_call("container.template.update", {"code": "club", "inside": "kinds", "parents": []})
        self.assertEqual(caught.exception.fields, {"parents": "required"})
        with self.assertRaises(Invalid) as caught:
            self.staff_call("container.template.update", {"code": "club", "inside": "nowhere", "standalone": False})
        self.assertEqual(caught.exception.fields, {"inside": "nowhere_to_go"})

    def test_parts_are_licensed_only_for_what_the_place_above_lacks(self):
        self.staff_call("container.template.update", {"code": "school", "entitlements": ["learning"]})
        self.call("container.template.build", {"code": "school", "name": "Mlimani"}, token=self.token)
        created = OutboxEvent.objects.filter(name="container.created", payload__template__in=["school", "department"])
        self.assertEqual([e.payload["entitlements"] for e in created], [["learning"], [], []])

    def test_requirements_are_checked_and_never_skipped(self):
        self.staff_call("container.template.update", {"code": "school",
                                                      "requirements": {"billing.subscription": {"plan": "x"}}})
        with self.assertRaises(Conflict) as caught:
            self.call("container.template.build", {"code": "school"}, token=self.token)
        self.assertEqual(caught.exception.code, "requirement_unchecked")
        with registry.use("container.template_requirement", PaidPlan()):
            with self.assertRaises(Forbidden):
                self.call("container.template.build", {"code": "school"}, token=self.token)
            PaidPlan.paid = {self.p.id}
            try:
                self.assertEqual(self.call("container.template.build", {"code": "school"}, token=self.token)
                                 ["status"], "built")
            finally:
                PaidPlan.paid = set()

    def test_a_build_can_wait_for_approval(self):
        self.staff_call("container.template.update", {"code": "school", "needs_approval": True})
        out = self.call("container.template.build", {"code": "school", "name": "Pending"}, token=self.token)
        self.assertEqual((out["status"], out["container"]), ("pending", None))
        waiting = self.staff_call("container.build.list")
        self.assertEqual([b["id"] for b in waiting["items"]], [out["build"]])
        done = self.staff_call("container.build.approve", {"id": out["build"]})
        self.assertEqual(done["status"], "built")
        top = Container.objects.get(id=done["container"])
        self.assertEqual((top.name, top.created_by), ("Pending", self.p.id))
        with self.assertRaises(Conflict):
            self.staff_call("container.build.reject", {"id": out["build"]})

    def test_staff_send_a_build_back_with_a_note_and_the_applicant_sends_it_again(self):
        saved = self.staff_call("container.template.update", {"code": "school", "needs_approval": True,
                                                              "requirements": {"form.application": {"form": "f"}}})
        self.assertEqual(saved["requirement_options"], {"form.application": {"form": "f"}})
        self.assertNotIn("requirement_options", self.call("container.template.show", {"code": "school"},
                                                          token=self.token))
        with registry.use("container.template_requirement", Application()):
            out = self.call("container.template.build", {"code": "school", "name": "Shule", "note": "Please"},
                            token=self.token)
            shown = self.staff_call("container.build.show", {"id": out["build"]})
            self.assertEqual(shown["evidence"], [{"requirement": "form.application",
                                                  "lines": [{"label": "Answer", "value": "first"}]}])
            self.assertEqual([(h["action"], h["note"]) for h in shown["history"]], [("submitted", "Please")])
            back = self.staff_call("container.build.return", {"id": out["build"], "note": "Add your licence."})
            self.assertEqual((back["status"], back["note"]), ("returned", "Add your licence."))
            with self.assertRaises(Conflict) as caught:
                self.staff_call("container.build.approve", {"id": out["build"]})
            self.assertEqual(caught.exception.code, "build_returned")
            mine = self.call("container.build.mine", token=self.token)
            self.assertEqual([(b["status"], b["note"], b["template_code"]) for b in mine["items"]],
                             [("returned", "Add your licence.", "school")])
            Application.answer = "second"
            try:
                again = self.call("container.build.resubmit", {"id": out["build"], "note": "Added."},
                                  token=self.token)
            finally:
                Application.answer = "first"
            self.assertEqual(again["status"], "pending")
            done = self.staff_call("container.build.approve", {"id": out["build"], "note": "Welcome."})
            self.assertEqual(done["status"], "built")
            seen = self.call("container.build.show_mine", {"id": out["build"]}, token=self.token)
        self.assertEqual([h["action"] for h in seen["history"]],
                         ["submitted", "returned", "resubmitted", "approved"])
        self.assertEqual(seen["evidence"][0]["lines"][0]["value"], "second")
        self.assertEqual(seen["note"], "Welcome.")
        reviewed = OutboxEvent.objects.filter(name="container.build.reviewed").order_by("id")
        self.assertEqual(len(reviewed), 4)

    def test_a_rejection_explains_itself_and_a_waiting_build_can_be_withdrawn(self):
        self.staff_call("container.template.update", {"code": "school", "needs_approval": True})
        first = self.call("container.template.build", {"code": "school"}, token=self.token)
        refused = self.staff_call("container.build.reject", {"id": first["build"], "note": "Not a school."})
        self.assertEqual((refused["status"], refused["note"]), ("rejected", "Not a school."))
        with self.assertRaises(Conflict) as caught:
            self.call("container.build.resubmit", {"id": first["build"]}, token=self.token)
        self.assertEqual(caught.exception.code, "build_rejected")
        second = self.call("container.template.build", {"code": "school"}, token=self.token)
        self.assertEqual(self.call("container.build.withdraw", {"id": second["build"]}, token=self.token)
                         ["status"], "withdrawn")
        with self.assertRaises(Invalid) as caught:
            self.staff_call("container.build.reject", {"id": second["build"], "note": "x" * 2001})
        self.assertEqual(caught.exception.fields, {"note": "too_long"})

    def test_building_inside_a_container(self):
        self.kind("faculty", "Faculty", can_be_root=True, isolates=True)
        self.staff_call("container.template.define", {"code": "dept_only", "name": "Dept", "kind": "department"})
        school = self.call("container.template.build", {"code": "school", "name": "Shule"}, token=self.token)
        self.grant(self.p, MANAGE, school["container"])
        inside = self.call("container.template.build_here", {"code": "dept_only", "name": "Music"},
                           token=self.token, container=school["container"], audience="manage")
        self.assertEqual(str(Container.objects.get(id=inside["container"]).parent_id), school["container"])
        archived = self.staff_call("container.template.update", {"code": "dept_only", "status": "archived"})
        self.assertEqual(archived["status"], "archived")
        listed = self.call("container.template.list", token=self.token)
        self.assertNotIn("dept_only", [t["code"] for t in listed])
