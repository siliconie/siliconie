import io
from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, registry
from siliconie.kernel.models import AuditRecord
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.authority.application import access
from siliconie.authority.models import Assignment, Role
from siliconie.container.interface import api as containers
from siliconie.identity.models import Identifier
from support import AuthorityTestCase


class Roles(AuthorityTestCase):
    def test_install_writes_the_suggested_roles_and_is_safe_to_run_again(self):
        codes = set(Role.objects.filter(container_id__isnull=True).values_list("code", flat=True))
        self.assertTrue({"member", "manager", "owner", "super_admin", "support"} <= codes)
        owner = Role.objects.get(code="owner", container_id__isnull=True)
        self.assertEqual(owner.wildcard, "*")
        self.assertIn("container.update", owner.permissions)
        self.assertFalse(Role.objects.get(code="super_admin").crosses_boundaries)
        self.assertTrue(Role.objects.get(code="place_admin").crosses_boundaries)
        self.assertTrue(Role.objects.get(code="support").crosses_boundaries)
        self.grant_command(self.person("Boss")[0], "super_admin")
        from siliconie.authority.application import roles

        roles.sync()
        self.assertEqual(Role.objects.filter(code="owner").count(), 1)

    def test_an_owner_or_a_manager_can_open_the_place_without_also_being_made_a_member(self):
        for code in ("owner", "manager"):
            self.assertIn("container.read", Role.objects.get(code=code, container_id__isnull=True).permissions)

    def test_an_invited_person_can_be_made_the_first_administrator(self):
        from types import SimpleNamespace

        from siliconie.identity.models import Identifier

        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_identity_invite", email="first@example.com", stdout=io.StringIO())
        self.settle()
        person = SimpleNamespace(id=Identifier.objects.get(value="first@example.com").person_id)
        self.assertFalse(containers.is_member(person.id, self.root.id))
        self.grant_command(person, "super_admin")
        self.assertTrue(containers.is_member(person.id, self.root.id))
        role = Role.objects.get(code="super_admin")
        self.assertTrue(Assignment.objects.filter(person_id=person.id, role_id=role.id, status="active").exists())

    def test_signing_up_gives_the_root_member_role(self):
        p, token = self.person()
        mine = self.call("authority.access.mine", token=token)
        self.assertEqual(mine["roles"], ["everyone", "member"])
        self.assertIn("container.workspace.create", mine["permissions"])
        self.assertNotIn("authority.platform.read", mine["permissions"])


class Workspaces(AuthorityTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.boss_token, self.org = self.owner()
        self.p, self.token = self.person("Asha")

    def manage(self, op, data=None, token=None, container=None):
        return self.call(op, data, token=token or self.boss_token, container=container or self.org["id"],
                         audience="manage")

    def join(self, token=None):
        self.manage("container.update", {"visibility": "public"})
        self.call("container.join", token=token or self.token, container=self.org["id"])

    def test_the_creator_owns_the_workspace(self):
        mine = self.call("authority.access.mine", token=self.boss_token, container=self.org["id"])
        self.assertIn("owner", mine["roles"])
        self.assertIn("container.update", mine["permissions"])
        self.assertNotIn("authority.platform.manage", mine["permissions"])
        self.manage("container.update", {"description": "Ours"})
        entry = AuditRecord.objects.filter(operation="container.update").latest("at")
        self.assertTrue(entry.decided_by.startswith("roles:role:"))

    def test_strangers_are_not_members(self):
        with self.assertRaises(Forbidden) as caught:
            self.call("container.member.list", token=self.token, container=self.org["id"], audience="manage")
        self.assertEqual(caught.exception.code, "not_member")

    def test_joining_gives_the_default_roles_and_nothing_more(self):
        self.join()
        mine = self.call("authority.access.mine", token=self.token, container=self.org["id"])
        self.assertEqual(mine["roles"], ["everyone", "member"])
        with self.assertRaises(Forbidden) as caught:
            self.manage("container.update", {"description": "x"}, token=self.token)
        self.assertEqual(caught.exception.code, "no_role")

    def test_platform_permissions_are_only_used_at_the_root(self):
        with self.assertRaises(Forbidden) as caught:
            self.call("authority.platform.role.list", token=self.boss_token, container=self.org["id"],
                      audience="platform")
        self.assertEqual(caught.exception.code, "platform_only")

    def test_roles_reach_down_to_the_next_boundary(self):
        team = self.manage("container.child.create", {"kind": "team", "name": "Sales"})
        inner = self.manage("container.child.create", {"kind": "organisation", "name": "Inner"})
        self.join()
        self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "manager"})
        self.assertIn("manager", self.call("authority.access.mine", token=self.token, container=team["id"])["roles"])
        mine = access.compute(self.p.id, self.ref(inner["id"]), timezone.now())
        self.assertEqual(mine.inside.roles, ("everyone",))
        self.assertFalse(mine.member)

    def test_platform_staff_reach_into_a_place_only_through_an_open_window_and_are_audited(self):
        from siliconie.authority.models import Crossing

        staff, staff_token = self.person("Staff")
        self.grant_command(staff, "place_admin")
        boss, boss_token = self.person("Root boss")
        self.grant_command(boss, "super_admin")
        # a super administrator runs the platform but does not reach into places
        with self.assertRaises(Forbidden):
            self.manage("container.update", {"description": "x"}, token=boss_token)
        # nor does a place administrator before opening access
        with self.assertRaises(Forbidden):
            self.manage("container.update", {"description": "x"}, token=staff_token)
        with self.assertRaises(Invalid):
            self.call("authority.crossing.open", {"container": self.org["id"], "reason": "fix"}, token=staff_token,
                      audience="platform")
        with self.assertRaises(Conflict):  # a super administrator holds no role that crosses
            self.call("authority.crossing.open", {"container": self.org["id"], "reason": "Checking a complaint"},
                      token=boss_token, audience="platform")
        opened = self.call("authority.crossing.open", {"container": self.org["id"], "reason": "Ticket 42: the owner "
                                                       "asked for help", "minutes": 30}, token=staff_token,
                           audience="platform")
        self.assertTrue(opened["open"])
        self.manage("container.update", {"description": "Seen by staff"}, token=staff_token)
        entry = AuditRecord.objects.filter(operation="container.update").latest("at")
        self.assertEqual(entry.decided_by, "roles:crossing:place_admin")
        # reads inside the place are audited too, but only when staff cross
        self.manage("authority.assignment.list", token=staff_token)
        self.assertTrue(AuditRecord.objects.filter(operation="authority.assignment.list",
                                                   decided_by="roles:crossing:place_admin").exists())
        self.manage("authority.assignment.list")
        self.assertEqual(AuditRecord.objects.filter(operation="authority.assignment.list").count(), 1)
        # the owners see who came in and why, and are told
        history = self.manage("authority.crossing.history")["items"]
        self.assertEqual((history[0]["name"], history[0]["reason"]), ("Staff", "Ticket 42: the owner asked for help"))
        # closing ends it at once
        self.call("authority.crossing.close", {"id": opened["id"]}, token=staff_token, audience="platform")
        with self.assertRaises(Forbidden):
            self.manage("container.update", {"description": "again"}, token=staff_token)
        # and a window that ran out counts no more
        self.call("authority.crossing.open", {"container": self.org["id"], "reason": "Ticket 43: one more look"},
                  token=staff_token, audience="platform")
        Crossing.objects.update(until=timezone.now() - timedelta(seconds=1))
        registry.one("kernel.cache").clear()
        with self.assertRaises(Forbidden):
            self.manage("container.update", {"description": "late"}, token=staff_token)
        # an ordinary root role does not cross
        with self.assertRaises(Forbidden):
            self.manage("container.update", {"description": "x"}, token=self.token)

    def test_without_windows_staff_reach_in_at_once_and_their_changes_are_told(self):
        from siliconie.kernel.models import OutboxEvent

        staff, staff_token = self.person("Staff")
        self.grant_command(staff, "place_admin")
        self.as_system("kernel.settings.set", {"key": "authority.crossing.required", "value": False},
                       container=self.root.id)
        registry.one("kernel.cache").clear()
        listed = self.call("authority.crossing.list", {"mine": True}, token=staff_token, audience="platform")
        self.assertFalse(listed["required"])
        before = OutboxEvent.objects.filter(name="kernel.change.told").count()
        self.manage("container.update", {"description": "Fixed by staff"}, token=staff_token)
        told = OutboxEvent.objects.filter(name="kernel.change.told").order_by("-created_at").first()
        self.assertEqual(OutboxEvent.objects.filter(name="kernel.change.told").count(), before + 1)
        self.assertEqual((told.payload["operation"], told.payload["actor"]), ("container.update", str(staff.id)))
        # a read is audited but not told, and the owner's own change is not told
        self.manage("authority.assignment.list", token=staff_token)
        self.manage("container.update", {"description": "Mine again"})
        self.assertEqual(OutboxEvent.objects.filter(name="kernel.change.told").count(), before + 1)

    def test_a_staff_role_grants_only_what_it_names_at_the_root(self):
        staff, staff_token = self.person("Staff")
        self.grant_command(staff, "place_admin")
        with self.assertRaises(Forbidden):
            self.call("container.update", {"description": "root"}, token=staff_token, audience="manage")
        listed = self.call("authority.crossing.list", {"mine": True}, token=staff_token, audience="platform")
        self.assertEqual(listed["items"], [])

    def test_open_to_members(self):
        self.join()
        with self.assertRaises(Forbidden):
            self.manage("container.member.list", token=self.token)
        self.manage("kernel.settings.set", {"key": "authority.open", "value": ["container.member.read"]})
        self.manage("container.member.list", token=self.token)

    def test_a_member_opens_the_place_whatever_role_they_hold(self):
        self.join()
        for role in list(Assignment.objects.filter(person_id=self.p.id, container_id=self.org["id"])):
            self.manage("authority.assignment.revoke", {"id": str(role.id)})
        self.assertNotIn("member", self.call("authority.access.mine", token=self.token,
                                             container=self.org["id"])["roles"])
        self.call("container.show", token=self.token, container=self.org["id"])
        with self.assertRaises(Forbidden):
            self.manage("container.member.list", token=self.token)
        self.manage("container.member.suspend", {"member": str(self.p.id)})
        with self.assertRaises(Forbidden):
            self.call("container.show", token=self.token, container=self.org["id"])

    def test_escalation_and_own_assignments(self):
        self.join()
        self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "manager"})
        other, other_token = self.person("Juma")
        self.join(other_token)
        with self.assertRaises(Conflict) as caught:
            self.manage("authority.assignment.grant", {"person": str(other.id), "role": "owner"}, token=self.token)
        self.assertEqual(caught.exception.code, "beyond_your_role")
        with self.assertRaises(Conflict) as caught:
            self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "member"}, token=self.token)
        self.assertEqual(caught.exception.code, "own_assignment")
        self.manage("authority.assignment.grant", {"person": str(other.id), "role": "manager"}, token=self.token)
        # a non-member cannot be given a role
        stranger, _ = self.person("Stranger")
        with self.assertRaises(Conflict) as caught:
            self.manage("authority.assignment.grant", {"person": str(stranger.id), "role": "member"})
        self.assertEqual(caught.exception.code, "not_member")

    def test_invitations_promise_only_roles_their_maker_holds(self):
        made = self.manage("container.invitation.create", {"type": "link", "roles": ["manager"], "max_uses": 5})
        self.call("container.invitation.accept", {"code": made["code"]}, token=self.token, container=self.org["id"])
        mine = self.call("authority.access.mine", token=self.token, container=self.org["id"])
        self.assertIn("manager", mine["roles"])
        # a manager cannot promise more than they hold, by invitation or by adding someone
        with self.assertRaises(Conflict) as caught:
            self.manage("container.invitation.create", {"type": "link", "roles": ["owner"]}, token=self.token)
        self.assertEqual(caught.exception.code, "beyond_your_role")
        other, _ = self.person("Juma")
        with self.assertRaises(Conflict):
            self.manage("container.member.add", {"person": str(other.id), "roles": ["owner"]}, token=self.token)
        with self.assertRaises(Invalid) as caught:
            self.manage("container.invitation.create", {"type": "link", "roles": ["nobody_offers_this"]})
        self.assertEqual(caught.exception.fields, {"roles": "unknown_role"})
        self.manage("container.member.add", {"person": str(other.id), "roles": ["manager"]}, token=self.token)

    def test_an_owner_hands_the_place_over(self):
        self.join()
        self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "manager"})
        with self.assertRaises(Conflict) as caught:
            self.manage("authority.owner.hand_over", {"person": str(self.boss.id)}, token=self.token)
        self.assertEqual(caught.exception.code, "not_owner")
        self.manage("authority.owner.hand_over", {"person": str(self.p.id)})
        self.assertIn("owner", self.call("authority.access.mine", token=self.token, container=self.org["id"])["roles"])
        self.assertNotIn("owner", self.call("authority.access.mine", token=self.boss_token,
                                            container=self.org["id"])["roles"])
        # staying an owner too
        self.manage("authority.owner.hand_over", {"person": str(self.boss.id), "stay": True}, token=self.token)
        for token in (self.token, self.boss_token):
            self.assertIn("owner", self.call("authority.access.mine", token=token, container=self.org["id"])["roles"])

    def test_the_last_owner_stays(self):
        with self.assertRaises(Conflict) as caught:
            self.call("container.leave", token=self.boss_token, container=self.org["id"])
        self.assertEqual(caught.exception.code, "last_owner")
        owner_assignment = Assignment.objects.get(person_id=self.boss.id, container_id=self.org["id"])
        with self.assertRaises(Conflict) as caught:
            self.manage("authority.assignment.revoke", {"id": str(owner_assignment.id)})
        self.assertEqual(caught.exception.code, "last_owner")
        self.join()
        self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "owner"})
        self.call("container.leave", token=self.boss_token, container=self.org["id"])
        owner_assignment.refresh_from_db()
        self.assertEqual(owner_assignment.status, "revoked")
        with self.assertRaises(Forbidden) as caught:
            self.call("authority.access.mine", token=self.boss_token, container=self.org["id"])
        self.assertEqual(caught.exception.code, "not_member")

    def test_roles_follow_membership(self):
        self.join()
        self.manage("container.member.suspend", {"member": str(self.p.id)})
        self.assertEqual(set(Assignment.objects.filter(person_id=self.p.id, container_id=self.org["id"])
                             .values_list("status", flat=True)), {"suspended"})
        self.manage("container.member.restore", {"member": str(self.p.id)})
        self.assertIn("container.read",
                      self.call("authority.access.mine", token=self.token, container=self.org["id"])["permissions"])
        self.manage("container.member.remove", {"member": str(self.p.id)})
        self.assertEqual(set(Assignment.objects.filter(person_id=self.p.id, container_id=self.org["id"])
                             .values_list("status", flat=True)), {"revoked"})

    def test_a_window(self):
        self.join()
        soon = timezone.now() + timedelta(hours=1)
        a = self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "manager",
                                                       "effective_from": soon.isoformat()})
        self.assertNotIn("manager", self.call("authority.access.mine", token=self.token,
                                              container=self.org["id"])["roles"])
        Assignment.objects.filter(id=a["id"]).update(effective_from=None,
                                                     effective_until=timezone.now() - timedelta(seconds=1))
        registry_clear()
        self.assertNotIn("manager", self.call("authority.access.mine", token=self.token,
                                              container=self.org["id"])["roles"])
        self.assertEqual(self.as_system("authority.assignment.expire")["expired"], 1)
        self.assertEqual(Assignment.objects.get(id=a["id"]).status, "expired")
        with self.assertRaises(Invalid):
            self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "manager",
                                                       "effective_until": timezone.now().isoformat()})

    def test_a_maximum_window_for_managers(self):
        self.join()
        self.manage("kernel.settings.set", {"key": "authority.assignment.max_duration", "value": "7d"})
        with self.assertRaises(Invalid):
            self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "manager"})
        until = timezone.now() + timedelta(days=3)
        self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "manager",
                                                   "effective_until": until.isoformat()})

    def test_custom_roles(self):
        self.join()
        role = self.manage("authority.role.create", {"code": "reviewer", "label": "Reviewer",
                                                     "permissions": ["container.member.read"], "audience": "manage"})
        a = self.manage("authority.assignment.grant", {"person": str(self.p.id), "role": "reviewer"})
        self.manage("container.member.list", token=self.token)
        with self.assertRaises(Conflict) as caught:
            self.manage("authority.role.delete", {"id": role["id"]})
        self.assertEqual(caught.exception.code, "role_in_use")
        self.manage("authority.assignment.revoke", {"id": a["id"]})
        self.manage("authority.role.delete", {"id": role["id"]})
        with self.assertRaises(Invalid):
            self.manage("authority.role.create", {"code": "staffish", "label": "x",
                                                  "permissions": ["authority.platform.manage"]})
        with self.assertRaises(Invalid):
            self.manage("authority.role.create", {"code": "ghost", "label": "x", "permissions": ["nope.nothing"]})
        listed = self.manage("authority.role.list")
        self.assertTrue(all(r["code"] != "super_admin" for r in listed["items"]))

    def test_assignment_list_and_access_of(self):
        self.join()
        listed = self.manage("authority.assignment.list", {"person": str(self.p.id)})
        self.assertEqual([i["role_code"] for i in listed["items"]], ["member"])
        of = self.manage("authority.access.of", {"person": str(self.p.id)})
        self.assertIn("container.read", of["permissions"])

    def test_check(self):
        self.join()
        found = self.call("authority.access.check", {"permissions": ["container.read", "container.update", "x.y"]},
                          token=self.token, container=self.org["id"])
        self.assertEqual(found, {"container.read": True, "container.update": False, "x.y": False})


def registry_clear():
    from siliconie.kernel import registry

    registry.one("kernel.cache").clear()


class Platform(AuthorityTestCase):
    def setUp(self):
        super().setUp()
        self.staff, self.token = self.person("Staff")
        self.grant_command(self.staff, "super_admin")

    def platform(self, op, data=None, token=None):
        return self.call(op, data, token=token or self.token, audience="platform")

    def test_platform_roles_take_additions_but_keep_suggestions(self):
        support = next(r for r in self.platform("authority.platform.role.list")["items"] if r["code"] == "support")
        changed = self.platform("authority.platform.role.update",
                                {"id": support["id"], "add": ["authority.entitlement.manage"]})
        self.assertIn("authority.entitlement.manage", changed["permissions"])
        with self.assertRaises(Invalid):
            self.platform("authority.platform.role.update", {"id": support["id"],
                                                             "remove": ["authority.access.explain"]})
        changed = self.platform("authority.platform.role.update", {"id": support["id"],
                                                                   "remove": ["authority.entitlement.manage"]})
        self.assertNotIn("authority.entitlement.manage", changed["permissions"])

    def test_support_can_explain_but_not_manage(self):
        helper, helper_token = self.person("Helper")
        self.platform("authority.platform.assignment.grant", {"container": str(self.root.id),
                                                              "person": str(helper.id), "role": "support"})
        boss, boss_token, org = self.owner()
        why = self.platform("authority.access.explain", {"person": str(boss.id), "container": org["id"],
                                                         "permission": "container.update"}, token=helper_token)
        self.assertEqual((why["allowed"], why["step"]), (True, "role"))
        why = self.platform("authority.access.explain", {"person": str(helper.id), "container": org["id"],
                                                         "permission": "container.update"}, token=helper_token)
        self.assertEqual(why["step"], "not_member")  # support reaches in only through an open window
        with self.assertRaises(Forbidden):
            self.platform("authority.platform.role.sync", token=helper_token)

    def test_only_a_super_admin_hands_out_super_admin(self):
        helper, helper_token = self.person("Helper")
        self.platform("authority.platform.assignment.grant", {"container": str(self.root.id),
                                                              "person": str(helper.id), "role": "support"})
        other, _ = self.person("Other")
        with self.assertRaises(Forbidden):
            self.platform("authority.platform.assignment.grant", {"container": str(self.root.id),
                                                                  "person": str(other.id), "role": "super_admin"},
                          token=helper_token)

    def test_entitlements(self):
        boss, boss_token, org = self.owner()
        ctx = self.ctx(boss, org["id"])
        from siliconie.authority.application import entitlements

        self.assertIsNone(entitlements.entitled(ctx, "crm.deal.create"))
        self.call("kernel.settings.set", {"key": "authority.entitlements.enforced", "value": True},
                  token=boss_token, container=org["id"], audience="manage")
        registry_clear()
        ctx = self.ctx(boss, org["id"])
        self.assertFalse(entitlements.entitled(ctx, "crm.deal.create"))
        self.assertTrue(entitlements.entitled(ctx, "container.update"))
        self.platform("authority.entitlement.set", {"container": org["id"], "keys": ["crm"]})
        self.assertTrue(entitlements.entitled(ctx, "crm.deal.create"))
        got = self.platform("authority.entitlement.get", {"container": org["id"]})
        self.assertEqual(got["effective"], ["crm"])
        # a place inside holding its own licence, as a template part does, loses it with the place above
        team = self.call("container.child.create", {"kind": "team", "name": "Sales"}, token=boss_token,
                         container=org["id"], audience="manage")
        self.platform("authority.entitlement.set", {"container": team["id"], "keys": ["crm", "chat"]})
        got = self.platform("authority.entitlement.get", {"container": org["id"]})
        self.assertEqual(got["inside"], [{"container": team["id"], "name": "Sales", "keys": ["chat", "crm"]}])
        out = self.platform("authority.entitlement.revoke", {"container": org["id"], "keys": ["crm"]})
        self.assertEqual((sorted(out["changed"]), out["own"]), (sorted([org["id"], team["id"]]), []))
        self.assertEqual(self.platform("authority.entitlement.get", {"container": team["id"]})["own"], ["chat"])
        self.assertFalse(entitlements.entitled(ctx, "crm.deal.create"))

    def test_personal_data(self):
        from siliconie.authority.application import personal

        exported = personal.export_assignments(None, self.staff.id)
        self.assertEqual({a["role"] for a in exported["assignments"]}, {"member", "super_admin"})
        self.assertEqual(personal.erase_assignments(None, self.staff.id), 2)
        self.assertEqual(access.compute(self.staff.id, self.ref(self.root), timezone.now()).inside.roles,
                         ("everyone",))


class Permissions(AuthorityTestCase):
    def test_staff_see_each_package_permissions_with_what_members_get(self):
        staff, token = self.person("Staff")
        self.grant_command(staff, "super_admin")
        found = self.call("authority.platform.permission.list", token=token, audience="platform")["packages"]
        container = next(p for p in found if p["name"] == "container")
        by_code = {r["code"]: r for r in container["permissions"]}
        self.assertTrue(by_code["container.read"]["member"])
        self.assertFalse(by_code["container.update"]["member"])
        self.assertTrue(by_code["container.update"]["label"])
        # what only the platform's root uses is not offered
        self.assertNotIn("container.template.manage", by_code)
        with self.assertRaises(Forbidden):
            self.call("authority.platform.permission.list", token=self.person("Asha")[1], audience="platform")


class AuthorityLayers(LayerTests):
    package = "siliconie.authority"


class Packages(AuthorityTestCase):
    def test_anyone_lists_packages_but_only_staff_see_versions(self):
        found = self.call("kernel.packages.list")
        names = {p["name"]: p for p in found["packages"]}
        self.assertEqual(names["authority"]["tier"], "core")
        self.assertNotIn("version", names["authority"])
        self.assertTrue(any(c["code"] == "payments" for c in found["categories"]))
        p, token = self.person()
        with self.assertRaises(Forbidden):
            self.call("kernel.packages.versions", token=token, audience="platform")
        self.grant_command(p, "support")
        versions = self.call("kernel.packages.versions", token=token, audience="platform")
        self.assertTrue(all(v["version"] for v in versions["packages"]))


class StaffInviteTests(AuthorityTestCase):
    def setUp(self):
        super().setUp()
        from siliconie.container.application.ports import store as cstore

        self.boss, self.boss_token = self.person("Boss")
        with system_context(self.root.id) as ctx:
            from siliconie.authority.application import assignments, roles

            assignments.grant(ctx, self.boss.id, self.ref(self.root), roles.by_code("super_admin", self.ref(self.root)))
        self.cstore = cstore

    def invite(self, data):
        return self.call("authority.platform.staff.invite", data, token=self.boss_token, audience="platform")

    def test_someone_who_signed_up_but_is_not_a_member_is_made_one_and_given_the_role(self):
        p, _token = self.person("Neema")
        m = self.cstore().memberships.get(self.root.id, p.id)
        m.status = "removed"
        self.cstore().memberships.save(m)
        email = Identifier.objects.get(person=p).value
        out = self.invite({"who": email, "role": "support"})
        self.assertEqual((out["created"], out["admitted"], out["role_code"]), (False, True, "support"))
        self.assertEqual(self.cstore().memberships.get(self.root.id, p.id).status, "active")

    def test_a_member_is_just_given_the_role(self):
        p, _token = self.person("Juma")
        email = Identifier.objects.get(person=p).value
        out = self.invite({"who": email.upper(), "role": "support"})
        self.assertEqual((out["created"], out["admitted"]), (False, False))

    def test_nobody_with_that_address_needs_a_name_to_make_an_account(self):
        from siliconie.kernel import Invalid

        with self.assertRaises(Invalid) as caught:
            self.invite({"who": "new.person@example.com", "role": "support"})
        self.assertEqual(caught.exception.fields, {"who": "not_signed_up"})
        out = self.invite({"who": "new.person@example.com", "role": "support", "display_name": "New Person"})
        self.assertEqual((out["created"], out["admitted"]), (True, True))

    def test_nobody_can_invite_themselves(self):
        email = Identifier.objects.get(person=self.boss).value
        with self.assertRaises(Exception) as caught:
            self.invite({"who": email, "role": "support"})
        self.assertEqual(caught.exception.code, "own_assignment")
