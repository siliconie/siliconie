from django.test import SimpleTestCase

from siliconie.kernel import Audience, ConfigurationError, Credentials, NotFound, Request, Role, command, execute
from siliconie.kernel.audiences import Audiences, audiences
from siliconie.kernel.describe import describe
from siliconie.kernel.models import AuditRecord
from siliconie.kernel.packages import Manifest, install
from siliconie.kernel.testing import KernelTestCase


class Declarations(SimpleTestCase):
    def test_the_kernel_declares_three_audiences_and_packages_add_more(self):
        self.assertEqual([a.name for a in audiences.all()], ["manage", "member", "partner", "platform"])
        self.assertEqual(audiences.get("platform").scope, "root")

    def test_role_suggestions_from_packages_are_combined(self):
        owner = {r.name: r for r in audiences.roles("manage")}["owner"]
        self.assertIn("kernel.settings.change", owner.permissions)
        self.assertIn("sample.note.delete", owner.permissions)
        self.assertEqual(owner.packages, {"kernel", "sample"})

    def test_an_operation_naming_an_undeclared_audience_is_refused(self):
        reg = Audiences()
        reg.declare(Audience("member"))
        reg.suggest("x", Role("owner", "nobody"))
        with self.assertRaises(ConfigurationError):
            reg.check()

    def test_a_role_may_only_bundle_its_own_packages_permissions(self):
        with self.assertRaises(ConfigurationError):
            install(Manifest(name="greedy", version="1", permissions=["greedy.x"],
                             roles=[Role("owner", "manage", ["kernel.secrets.read"])]))

    def test_names_are_checked(self):
        with self.assertRaises(ConfigurationError):
            Audience("Bad Name")
        with self.assertRaises(ConfigurationError):
            Audience("ok", scope="everywhere")


class Interfaces(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.token, self.actor = self.auth.issue()
        for p in ("sample.note.create", "sample.note.read", "sample.note.delete", "kernel.settings.change",
                  "kernel.settings.read", "kernel.capabilities.read"):
            self.grants.grant(self.actor, p, self.org)

    def via(self, audience, operation, data=None):
        return execute(Request(operation=operation, input=data, container=self.org.id, audience=audience,
                               credentials=Credentials({"authorization": f"Bearer {self.token}"})))

    def test_an_interface_offers_only_its_audiences_operations(self):
        self.via("member", "sample.note.create", {"title": "a"})
        with self.assertRaises(NotFound) as caught:
            self.via("member", "kernel.settings.show")
        self.assertEqual(caught.exception.code, "unknown_operation")
        self.via("manage", "kernel.settings.show")
        with self.assertRaises(NotFound):
            self.via("manage", "sample.note.create", {"title": "a"})

    def test_operations_without_an_audience_are_in_every_interface(self):
        for audience in ("member", "manage", "platform", "partner"):
            self.via(audience, "kernel.capabilities")

    def test_an_unknown_audience_offers_nothing(self):
        with self.assertRaises(NotFound):
            self.via("nobody", "kernel.capabilities")

    def test_capabilities_follow_the_interface(self):
        member = [c["operation"] for c in self.via("member", "kernel.capabilities").data]
        manage = [c["operation"] for c in self.via("manage", "kernel.capabilities").data]
        self.assertIn("sample.note.create", member)
        self.assertNotIn("kernel.settings.set", member)
        self.assertIn("kernel.settings.set", manage)
        self.assertNotIn("sample.note.create", manage)

    def test_the_audit_records_the_interface(self):
        self.via("member", "sample.note.create", {"title": "a"})
        self.assertEqual(AuditRecord.objects.get(operation="sample.note.create").audience, "member")

    def test_the_context_knows_the_interface(self):
        self.grants.grant(self.actor, "sample.ping", self.org)
        self.assertEqual(self.via("partner", "sample.ping").data["audience"], "partner")

    def test_describe_can_show_one_interface(self):
        doc = describe(audience="partner")
        self.assertEqual([a["name"] for a in doc["audiences"]], ["partner"])
        self.assertEqual([r["name"] for r in doc["roles"]], ["viewer"])
        names = [op["name"] for op in doc["operations"]]
        self.assertIn("sample.note.list", names)
        self.assertNotIn("sample.note.create", names)
