import io
import json

from django.core.management import call_command

from siliconie.kernel import ANONYMOUS
from siliconie.kernel.describe import describe
from siliconie.kernel.testing import KernelTestCase


class Describe(KernelTestCase):
    def ops(self, packages=None):
        return {op["name"]: op for op in describe(packages)["operations"]}

    def test_inputs_are_described_as_strict_json_schema(self):
        create = self.ops()["sample.note.create"]
        self.assertEqual(create["input"], {
            "type": "object", "additionalProperties": False, "required": ["title"],
            "properties": {"title": {"type": "string"}, "fail": {"type": "boolean", "default": False},
                       "pinned": {"type": "boolean", "default": False}},
        })
        self.assertEqual(create["kind"], "command")
        self.assertEqual(create["permission"], "sample.note.create")

    def test_paged_lists_show_their_cursor(self):
        props = self.ops()["sample.note.list"]["input"]["properties"]
        self.assertEqual(props["limit"], {"type": "integer", "default": 50})
        self.assertEqual(props["cursor"], {"type": "string", "default": ""})

    def test_limits_and_anonymity_are_described(self):
        ping = self.ops()["sample.ping"]
        self.assertTrue(ping["anonymous"])
        self.assertEqual(ping["limits"], [{"count": 3, "seconds": 60, "per": "address"}])

    def test_internal_operations_are_left_out(self):
        self.assertNotIn("kernel.delivery.dispatch", self.ops())
        self.assertIn("kernel.settings.set", self.ops())

    def test_a_package_can_be_described_alone(self):
        self.assertTrue(all(n.startswith("sample.") for n in self.ops(["sample"])))

    def test_the_command_prints_json(self):
        out = io.StringIO()
        call_command("siliconie_schema", "sample", stdout=out)
        self.assertIn("sample.note.create", [op["name"] for op in json.loads(out.getvalue())["operations"]])

    def test_clients_can_fetch_it(self):
        org = self.directory.add()
        self.grants.grant(ANONYMOUS, "kernel.capabilities.read", org)
        got = self.call("kernel.operations.describe", {"package": "sample"}, container=org).data
        self.assertIn("sample.ping", [op["name"] for op in got["operations"]])
