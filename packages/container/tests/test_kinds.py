from unittest import mock

from siliconie.kernel import types
from siliconie.kernel.isolation import system_context

from siliconie.container.application import containers, kinds
from siliconie.container.application.ports import store
from siliconie.container.interface import api
from siliconie.container.interface import shapes
from support import ContainerTestCase


class KindsAsTypes(ContainerTestCase):
    def test_the_base_and_its_kinds_are_types(self):
        self.assertEqual(types.kinds("container"), ["container.organisation", "container.platform"])
        self.assertEqual(types.hooks("container.platform"), ["container.kind"])
        self.assertEqual({c: d.type for c, d in kinds.declared().items()},
                         {"platform": "container.platform", "organisation": "container.organisation"})
        self.assertEqual(api.kind_type("organisation"), "container.organisation")
        self.assertIsNone(api.kind_type("team"))  # added at runtime, as staff do

    def test_install_writes_the_declared_kinds_from_their_plug_ins(self):
        platform = store().kinds.get("platform")
        self.assertEqual((platform.name, platform.can_be_root, platform.isolates, platform.package),
                         ("Platform", True, True, "container"))
        self.assertEqual(platform.defaults, {"container.join_on_sign_up": True})
        self.assertEqual(shapes.kind(platform)["type"], "container.platform")
        self.assertEqual(api.sync_kinds(), [])  # nothing more to add

    def test_sync_keeps_staff_changes_and_restores_the_declared_shape(self):
        org = store().kinds.get("organisation")
        org.name, org.abstract, org.package = "Workspace", True, ""
        store().kinds.save(org)
        self.assertEqual(api.sync_kinds(), [])
        org = store().kinds.get("organisation")
        self.assertEqual((org.name, org.abstract, org.package), ("Workspace", False, "container"))

    def test_a_runtime_kind_takes_the_hooks_of_the_nearest_declared_kind(self):
        self.kind("branch", "Branch", parent="organisation")
        self.kind("desk", "Desk", parent="branch")
        self.assertIsInstance(kinds.hook("desk"), kinds.OrganisationKind)
        self.assertIsInstance(kinds.hook("team"), kinds.AnyKind)
        self.assertIsInstance(kinds.hook("unknown"), kinds.AnyKind)
        self.assertTrue(api.kind_is_a("desk", "organisation"))
        self.assertFalse(api.kind_is_a("team", "organisation"))

    def test_hooks_run_when_containers_are_made_and_change_status(self):
        p, token = self.person()
        with mock.patch.object(kinds.OrganisationKind, "on_create") as made, \
                mock.patch.object(kinds.OrganisationKind, "describe", return_value={}) as described:
            with system_context() as ctx:
                org = containers.create(ctx, kind="organisation", name="Acme", parent=None, creator=p.id)
            self.assertEqual(made.call_args.args[1].id, org.id)
            self.assertEqual(shapes.container(org)["details"], {})
            described.assert_called_once_with([org.id])
        with mock.patch.object(kinds.AnyKind, "on_status") as changed:
            with system_context(self.root.id) as ctx:
                team = containers.create(ctx, kind="team", name="Ops", parent=containers.get(org.id))
                containers.change_status(ctx, team, "suspend")
            self.assertEqual((changed.call_args.args[1].status, changed.call_args.args[2]), ("suspended", "active"))
