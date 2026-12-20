from django.test import SimpleTestCase

from siliconie.kernel import ConfigurationError, Invalid, Limited, NotFound, TypeSpec, types
from siliconie.kernel.models import AuditRecord
from siliconie.kernel.packages import Integration, Manifest, check_requirements, installed, integrate
from siliconie.kernel.testing import KernelTestCase
from siliconie.kernel.versions import satisfies


class Versions(SimpleTestCase):
    def test_ranges(self):
        self.assertTrue(satisfies("1.2.0", ">=1.0,<2"))
        self.assertFalse(satisfies("2.0", ">=1.0,<2"))
        self.assertTrue(satisfies("1.0.0", "==1"))
        self.assertTrue(satisfies("0.1.0.dev0", "<0.1"))
        self.assertFalse(satisfies("1.0rc1", ">=1.0"))
        self.assertTrue(satisfies("1.4", "!=1.3"))
        with self.assertRaises(ConfigurationError):
            satisfies("1.0", "~1.0")

    def test_a_requirement_out_of_range_is_refused(self):
        installed["needy"] = Manifest(name="needy", version="1.0", requires={"kernel": ">=9"})
        try:
            with self.assertRaises(ConfigurationError):
                check_requirements()
        finally:
            del installed["needy"]


    def test_an_integration_loads_only_with_the_other_package(self):
        # A module that does not exist: importing it would fail, so it must not be imported.
        installed["linked"] = Manifest(name="linked", version="1.0", integrations=[
            Integration("absent", "siliconie.linked.with_absent"),
            Integration("kernel", "siliconie.linked.with_new_kernel", ">=99")])
        try:
            integrate()
            installed["linked"] = Manifest(name="linked", version="1.0",
                                           integrations=[Integration("kernel", "siliconie.other.module")])
            with self.assertRaises(ConfigurationError):  # only its own modules
                integrate()
        finally:
            del installed["linked"]

    def test_a_package_may_say_only_its_own_types_or_traits_are_implemented(self):
        from siliconie.kernel.packages import install

        with self.assertRaisesRegex(ConfigurationError, "neither is its own"):
            install(Manifest("claimx", "1.0", implements={"other.thing": ["other.trait"]}))
        with self.assertRaisesRegex(ConfigurationError, "is not other's"):
            install(Manifest("claimy", "1.0", integrations=[
                Integration("other", "siliconie.claimy.with_other", implements={"third.thing": ["claimy.trait"]})]))
        with self.assertRaisesRegex(ConfigurationError, "which is not its own"):
            install(Manifest("claimz", "1.0", integrations=[
                Integration("other", "siliconie.claimz.with_other", implements={"other.thing": ["third.trait"]})]))
        own = TypeSpec("claimo.thing")
        with self.assertRaisesRegex(ConfigurationError, "which is not other's"):
            install(Manifest("claimo", "1.0", types=[own], integrations=[
                Integration("other", "siliconie.claimo.with_other", implements={"claimo.thing": ["third.trait"]})]))
        fine = Manifest("claimo", "1.0", types=[own], integrations=[  # its own type, for where the other is there
            Integration("other", "siliconie.claimo.with_other", implements={"claimo.thing": ["other.trait"]})])
        with types.use("claimo"):
            install(fine)
            self.assertFalse(types.implements("claimo.thing", "other.trait"))
            del installed["claimo"]
        for name in ("claimx", "claimy", "claimz", "claimo"):
            self.assertNotIn(name, installed)


class PerContainer(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.team = self.directory.add("team", parent=self.org, isolating=False)
        self.token, self.actor = self.auth.issue()
        for c in (self.org, self.team):
            for p in ("sample.note.create", "sample.note.read", "kernel.settings.change"):
                self.grants.grant(self.actor, p, c)

    def set(self, container, key, value):
        self.call("kernel.settings.set", {"key": key, "value": value}, token=self.token, container=container)

    def test_a_package_turned_off_is_hidden_below(self):
        self.set(self.org, "kernel.packages.disabled", ["sample"])
        for c in (self.org, self.team):
            with self.assertRaises(NotFound):
                self.call("sample.note.list", token=self.token, container=c)

    def test_the_kernel_cannot_be_turned_off(self):
        with self.assertRaises(Invalid):
            self.set(self.org, "kernel.packages.disabled", ["kernel"])

    def test_handlers_add_detail_to_the_audit_entry(self):
        out = self.call("sample.note.create", {"title": "x"}, token=self.token, container=self.org).data
        entry = AuditRecord.objects.get(operation="sample.note.create")
        self.assertEqual((entry.changed, entry.resource_id), (["title"], out["id"]))

    def test_a_container_can_tighten_a_rate_limit(self):
        self.set(self.org, "kernel.rate_limits", {"sample.note.create": {"count": 2, "seconds": 60}})
        for _ in range(2):
            self.call("sample.note.create", {"title": "x"}, token=self.token, container=self.team)
        with self.assertRaises(Limited):
            self.call("sample.note.create", {"title": "x"}, token=self.token, container=self.team)

    def test_a_command_without_limits_of_its_own_has_the_default_ones(self):
        from unittest import mock
        from siliconie.kernel import pipeline
        from siliconie.kernel.operations import Limit

        with mock.patch.object(pipeline, "DEFAULT_COMMAND_LIMITS", (Limit(3, 60),)):
            for _ in range(3):
                self.call("sample.note.create", {"title": "x"}, token=self.token, container=self.team)
            with self.assertRaises(Limited):
                self.call("sample.note.create", {"title": "x"}, token=self.token, container=self.team)
