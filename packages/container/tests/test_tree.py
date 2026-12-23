import io
from uuid import UUID

from django.core.management import call_command
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.conformance import ContainerDirectoryConformance
from siliconie.kernel.models import OutboxEvent, SettingValue
from siliconie.kernel.settings import changed
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.actor.interface import api as actors
from siliconie.container.application.directory import StoredDirectory
from siliconie.container.application.ports import store
from siliconie.container.models import Container, Kind, Membership, Template
from support import MANAGE, MEMBER, PLATFORM, ContainerTestCase


def setting(container_id, key, value):
    SettingValue.objects.update_or_create(container_id=container_id, key=key,
                                          defaults={"value": value, "updated_at": timezone.now()})
    changed(key)


def start(case, kind, name):
    """A place standing on its own, started by staff from a template of that kind."""
    code = f"t_{kind}"
    if not Template.objects.filter(code=code).exists():
        case.staff_call("container.template.define", {"code": code, "name": name, "kind": kind})
    return case.staff_call("container.template.build_for", {"code": code, "name": name})


class Install(ContainerTestCase):
    def test_install_makes_the_root_once(self):
        self.assertEqual(self.root.kind, "platform")
        out = io.StringIO()
        call_command("siliconie_container_install", stdout=out)
        self.assertIn(str(self.root.id), out.getvalue())
        self.assertEqual(Container.objects.filter(parent_id__isnull=True).count(), 1)
        ref = self.ref(self.root)
        self.assertEqual((ref.path, ref.boundary, ref.kind), ((self.root.id,), self.root.id, "platform"))
        self.assertTrue(Kind.objects.get(code="platform").package)

    def test_an_older_top_level_place_never_takes_the_platforms_place(self):
        from datetime import datetime, timezone as tz

        from siliconie.container.interface import api

        p, token = self.person()
        self.grant(p, MEMBER, self.root)
        org = self.workspace(token)
        Container.objects.filter(id=org["id"]).update(parent_id=None, path=[org["id"]],
                                                       created_at=datetime(2020, 1, 1, tzinfo=tz.utc))
        self.assertEqual(api.root().id, self.root.id)


class Workspaces(ContainerTestCase):
    def test_a_person_makes_a_workspace_and_owns_it(self):
        p, token = self.person()
        self.grant(p, MEMBER, self.root)
        org = self.workspace(token, visibility="public")
        self.assertEqual((org["kind"], org["slug"], org["parent"]), ("organisation", "acme", None))
        self.assertEqual(actors.actor(UUID(org["actor"])).represents, str(org["id"]))
        mine = self.call("container.mine", token=token)
        self.assertEqual([m["container"]["id"] for m in mine["items"]], [org["id"]])
        joined = OutboxEvent.objects.filter(name="container.member.joined").last()
        self.assertEqual(joined.payload["roles"], ["owner"])
        # The workspace is its own boundary.
        self.assertEqual(str(self.ref(org["id"]).boundary), org["id"])

    def test_slugs_are_free_among_siblings(self):
        p, token = self.person()
        self.grant(p, MEMBER, self.root)
        self.assertEqual(self.workspace(token)["slug"], "acme")
        self.assertEqual(self.workspace(token)["slug"], "acme-2")
        with self.assertRaises(Invalid) as caught:
            self.workspace(token, slug="acme")
        self.assertEqual(caught.exception.fields, {"slug": "taken"})

    def test_workspaces_can_be_closed_and_kinds_must_stand_alone(self):
        p, token = self.person()
        self.grant(p, MEMBER, self.root)
        with self.assertRaises(Conflict) as caught:
            self.call("container.workspace.create", {"kind": "team", "name": "Loose"}, token=token)
        self.assertEqual(caught.exception.code, "not_a_root_kind")
        setting(self.root.id, "container.workspaces.open", False)
        with self.assertRaises(Conflict) as caught:
            self.workspace(token)
        self.assertEqual(caught.exception.code, "workspaces_closed")


class Seeing(ContainerTestCase):
    def test_belonging_to_the_root_shows_nothing_private_under_it(self):
        from siliconie.container.models import Membership

        self.kind("ward", "Ward", parents=["platform"])
        staff, staff_token = self.person("staff@example.com", "Staff")
        self.grant(staff, MEMBER + MANAGE, self.root)
        ward = self.call("container.child.create", {"kind": "ward", "name": "Ward 4", "visibility": "private"},
                         token=staff_token, container=self.root, audience="manage")
        p, token = self.person()
        self.grant(p, MEMBER, self.root)
        Membership.objects.create(container_id=self.root.id, member_id=p.id, joined_at=timezone.now())
        ids = lambda: [c["id"] for c in self.call("container.children", {}, token=token)["items"]]  # noqa: E731
        self.assertNotIn(ward["id"], ids())
        Membership.objects.create(container_id=ward["id"], member_id=p.id, joined_at=timezone.now())
        self.assertIn(ward["id"], ids())


class Children(ContainerTestCase):
    def setUp(self):
        super().setUp()
        self.p, self.token, self.org = self.owner()

    def child(self, name="Sales", kind="team", **extra):
        return self.call("container.child.create", {"kind": kind, "name": name, **extra}, token=self.token,
                         container=self.org["id"], audience="manage")

    def test_a_child_sits_under_its_parent_inside_its_boundary(self):
        self.kind("ward", "Ward", parents=["platform"])
        team = self.child()
        ref = self.ref(team["id"])
        self.assertEqual([str(i) for i in ref.path], [self.org["id"], team["id"]])
        self.assertEqual(str(ref.boundary), self.org["id"])
        with self.assertRaises(Conflict) as caught:
            self.child(kind="ward", name="Nested")
        self.assertEqual(caught.exception.code, "kind_not_allowed_here")

    def test_limits_come_from_settings(self):
        setting(self.org["id"], "container.children.max", 1)
        self.child()
        with self.assertRaises(Conflict) as caught:
            self.child("Support")
        self.assertEqual(caught.exception.code, "too_many_children")
        setting(self.org["id"], "container.children.max", 0)
        setting(self.org["id"], "container.depth.max", 2)
        team = self.child("Support")
        self.grant(self.p, MANAGE, team["id"])
        with self.assertRaises(Conflict) as caught:
            self.call("container.child.create", {"kind": "team", "name": "Deeper"}, token=self.token,
                      container=team["id"], audience="manage")
        self.assertEqual(caught.exception.code, "too_deep")
        # a limit counts from the place that sets it: set on the team, the team is level 1
        setting(team["id"], "container.depth.max", 2)
        self.call("container.child.create", {"kind": "team", "name": "Deeper"}, token=self.token,
                  container=team["id"], audience="manage")

    def test_a_broad_kind_admits_the_kinds_below_it(self):
        self.kind("group", "Group", abstract=True)
        self.kind("club", "Club", parent="group")
        setting(self.org["id"], "container.children.kinds", ["group"])
        self.child("Chess", kind="club")
        with self.assertRaises(Conflict):
            self.child()
        with self.assertRaises(Invalid) as caught:
            self.child("Any", kind="group")
        self.assertEqual(caught.exception.fields, {"kind": "abstract"})

    def test_suspending_a_child_closes_everything_inside_it(self):
        team = self.child()
        self.grant(self.p, [*MEMBER, *MANAGE], team["id"])
        inner = self.call("container.child.create", {"kind": "team", "name": "Inner"}, token=self.token,
                          container=team["id"], audience="manage")
        self.grant(self.p, MEMBER, inner["id"])
        self.call("container.child.suspend", {"id": team["id"]}, token=self.token, container=self.org["id"],
                  audience="manage")
        for cid in (team["id"], inner["id"]):
            with self.assertRaises(NotFound):
                self.call("container.show", token=self.token, container=cid)
        self.call("container.child.restore", {"id": team["id"]}, token=self.token, container=self.org["id"],
                  audience="manage")
        self.assertEqual(self.call("container.show", token=self.token, container=inner["id"])["name"], "Inner")

    def test_a_container_cannot_close_itself(self):
        with self.assertRaises(NotFound):
            self.call("container.child.suspend", {"id": self.org["id"]}, token=self.token,
                      container=self.org["id"], audience="manage")

    def test_updates_check_the_version(self):
        shown = self.call("container.update", {"name": "Acme Ltd", "version": self.org["version"]},
                          token=self.token, container=self.org["id"], audience="manage")
        self.assertEqual((shown["name"], shown["version"]), ("Acme Ltd", self.org["version"] + 1))
        with self.assertRaises(Conflict) as caught:
            self.call("container.update", {"name": "Stale", "version": self.org["version"]}, token=self.token,
                      container=self.org["id"], audience="manage")
        self.assertEqual(caught.exception.code, "stale_version")
        self.assertEqual(actors.actor(UUID(str(self.org["actor"]))).display_name, "Acme Ltd")

    def test_moving_a_child_between_containers_you_manage(self):
        team = self.child()
        self.grant(self.p, MANAGE, team["id"])
        inner = self.call("container.child.create", {"kind": "team", "name": "Inner"}, token=self.token,
                          container=team["id"], audience="manage")
        other = self.child("Support")
        self.grant(self.p, MANAGE, inner["id"])
        with self.assertRaises(Conflict) as caught:
            self.call("container.child.move", {"id": team["id"], "parent": inner["id"]}, token=self.token,
                      container=self.org["id"], audience="manage")
        self.assertEqual(caught.exception.code, "move_into_itself")
        from siliconie.kernel import Forbidden

        with self.assertRaises(Forbidden):
            self.call("container.child.move", {"id": team["id"], "parent": other["id"]}, token=self.token,
                      container=self.org["id"], audience="manage")
        self.grant(self.p, MANAGE, other["id"])
        self.call("container.child.move", {"id": team["id"], "parent": other["id"]}, token=self.token,
                  container=self.org["id"], audience="manage")
        self.assertEqual([str(i) for i in self.ref(inner["id"]).path],
                         [self.org["id"], other["id"], team["id"], inner["id"]])


class Platform(ContainerTestCase):
    def setUp(self):
        super().setUp()
        self.staff, self.token = self.person("staff@example.com", "Staff")
        self.grant(self.staff, PLATFORM, self.root)

    def staff_call(self, op, data=None):
        return self.call(op, data, token=self.token, audience="platform")

    def test_answers_get_each_places_name_in_one_lookup(self):
        from siliconie.container.interface import api

        shop = start(self, "organisation", "Corner Shop")
        carrier = start(self, "organisation", "Fast Carrier")
        page = {"items": [{"carrier": carrier["id"], "shipper": shop["id"]}, {"carrier": None, "shipper": "nope"}],
                "next": None}
        api.with_names(page, "carrier", "shipper")
        self.assertEqual(page["items"][0], {"carrier": carrier["id"], "shipper": shop["id"],
                                            "carrier_name": "Fast Carrier", "shipper_name": "Corner Shop"})
        self.assertEqual(page["items"][1]["carrier_name"], None)
        self.assertEqual(page["items"][1]["shipper_name"], None)
        one = api.with_names({"agent": UUID(carrier["id"])}, "agent", "missing")
        self.assertEqual(one, {"agent": UUID(carrier["id"]), "agent_name": "Fast Carrier"})
        self.assertEqual(api.names([]), {})

    def test_kinds_are_managed_and_shipped_ones_kept(self):
        self.staff_call("container.kind.create", {"code": "school", "name": "School", "can_be_root": True,
                                                  "isolates": True,
                                                  "defaults": {"container.invitations.open": False}})
        with self.assertRaises(Invalid) as caught:
            self.staff_call("container.kind.update", {"code": "school", "parent": "school"})
        self.assertEqual(caught.exception.fields, {"parent": "loop"})
        with self.assertRaises(Invalid):
            self.staff_call("container.kind.create", {"code": "bad", "name": "Bad",
                                                      "defaults": {"nope.setting": 1}})
        with self.assertRaises(Conflict):
            self.staff_call("container.kind.archive", {"code": "platform"})
        tree = self.staff_call("container.kind.tree")
        self.assertIn("school", [k["code"] for k in tree])
        school = start(self, "school", "Shule")
        self.assertFalse(SettingValue.objects.get(container_id=school["id"],
                                                  key="container.invitations.open").value)

    def test_a_narrower_kind_starts_from_its_broader_kinds_defaults(self):
        self.staff_call("container.kind.create", {"code": "school", "name": "School", "can_be_root": True,
                                                  "defaults": {"container.invitations.open": False,
                                                               "container.depth.max": 3}})
        self.staff_call("container.kind.create", {"code": "primary_school", "name": "Primary school",
                                                  "parent": "school", "can_be_root": True,
                                                  "defaults": {"container.depth.max": 2}})
        node = next(k for k in self.staff_call("container.kind.tree") if k["code"] == "school")["children"][0]
        self.assertEqual(node["inherited"], {"container.invitations.open": False})
        made = start(self, "primary_school", "Mlimani")
        values = dict(SettingValue.objects.filter(container_id=made["id"]).values_list("key", "value"))
        self.assertEqual((values["container.invitations.open"], values["container.depth.max"]), (False, 2))

    def test_staff_find_suspend_and_move(self):
        a = start(self, "organisation", "Alpha")
        b = start(self, "organisation", "Beta")
        found = self.staff_call("container.find", {"text": "alp"})
        self.assertEqual([c["id"] for c in found["items"]], [a["id"]])
        self.staff_call("container.suspend", {"id": a["id"]})
        self.assertFalse(self.ref(a["id"]).active)
        with self.assertRaises(Conflict) as caught:
            self.staff_call("container.suspend", {"id": str(self.root.id)})
        self.assertEqual(caught.exception.code, "own_container")
        self.kind("team", "Team")
        t = start(self, "organisation", "Gamma")
        with self.assertRaises(Conflict):
            self.staff_call("container.move", {"id": t["id"], "parent": b["id"]})  # roots stay roots
        team = store().containers.get(b["id"])
        self.assertTrue(team.active)
        # started for someone, they are its first member and owner; nobody unknown can be named
        p, _token = self.person("first@example.com", "First")
        d = self.staff_call("container.template.build_for", {"code": "t_organisation", "name": "Delta",
                                                             "owner": str(p.id)})
        self.assertTrue(Membership.objects.filter(container_id=d["id"], member_id=p.id).exists())
        with self.assertRaises(Invalid):
            self.staff_call("container.template.build_for", {"code": "t_organisation", "owner": str(d["id"])})


class ContainerLayers(LayerTests):
    package = "siliconie.container"


class ContainerAttacks(AttackTests):
    packages = ["container"]


class DirectoryConforms(ContainerDirectoryConformance, ContainerTestCase):
    def make(self):
        return StoredDirectory()

    def existing(self):
        return self.root.id

