import io
import tempfile
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

from siliconie.http.application.sdk import generate
from siliconie.http.domain.typescript import to_typescript, type_name


class Types(SimpleTestCase):
    def test_simple_types(self):
        self.assertEqual(to_typescript({}), "unknown")
        self.assertEqual(to_typescript({"type": "string", "format": "uuid"}), "string")
        self.assertEqual(to_typescript({"type": "integer"}), "number")
        self.assertEqual(to_typescript({"type": "null"}), "null")
        self.assertEqual(to_typescript({"enum": ["a", 1]}), '"a" | 1')
        self.assertEqual(to_typescript({"anyOf": [{"type": "string"}, {"type": "null"}]}), "string | null")
        self.assertEqual(to_typescript({"type": "array", "items": {"type": "boolean"}}), "Array<boolean>")
        self.assertEqual(to_typescript({"type": "object", "additionalProperties": {"type": "string"}}),
                         "Record<string, string>")
        self.assertEqual(to_typescript({"type": "object", "properties": {}, "additionalProperties": False}),
                         "Record<string, never>")

    def test_objects_mark_what_an_input_may_leave_out(self):
        schema = {"type": "object", "required": ["id"], "properties": {
            "id": {"type": "string"}, "limit": {"type": "integer", "default": 50, "description": "How many."},
            "odd-name": {"type": "boolean"}}}
        self.assertEqual(to_typescript(schema), '{\n  id: string;\n  /** How many. */\n  limit?: number;\n'
                                                '  "odd-name"?: boolean;\n}')
        self.assertNotIn("?", to_typescript(schema, output=True))

    def test_names(self):
        self.assertEqual(type_name("identity.sign_in.start", "Input"), "IdentitySignInStartInput")


class Generator(SimpleTestCase):
    def test_every_client_operation_is_typed(self):
        text = generate()
        self.assertIn("export interface Operations {", text)
        self.assertIn('"identity.sign_in.start": {', text)
        self.assertIn("export type IdentitySignInStartInput = {", text)
        self.assertIn('export type Audience = "manage" | "member" | "platform";', text)
        self.assertIn("} as const;", text)
        self.assertIn('"identity.sign_in.start": {\n    kind: "command";\n    audience: Audience;', text)
        self.assertNotIn("kernel.delivery.dispatch", text)  # internal operations stay out
        self.assertEqual(text, generate())

    def test_the_command_writes_and_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "src" / "operations.ts"
            call_command("siliconie_sdk", out=str(out), stdout=io.StringIO())
            call_command("siliconie_sdk", out=str(out), check=True, stdout=io.StringIO())
            out.write_text("stale", encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("siliconie_sdk", out=str(out), check=True, stdout=io.StringIO())
