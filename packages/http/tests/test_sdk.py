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


class Dart(SimpleTestCase):
    def test_types_and_names(self):
        from siliconie.http.domain.dart import camel, literal, nullable, to_dart

        self.assertEqual(to_dart({}), "dynamic")
        self.assertEqual(to_dart({"type": "integer"}), "int")
        self.assertEqual(to_dart({"anyOf": [{"type": "string", "format": "uuid"}, {"type": "null"}]}), "String")
        self.assertTrue(nullable({"anyOf": [{"type": "string"}, {"type": "null"}]}))
        self.assertEqual(to_dart({"anyOf": [{"type": "string"}, {"type": "integer"}]}), "dynamic")
        self.assertEqual(to_dart({"type": "array", "items": {"type": "object"}}), "List<Map<String, dynamic>>")
        self.assertEqual(to_dart({"enum": ["a", "b"]}), "String")
        self.assertEqual((camel("sale.create"), camel("sign_in", upper=True), camel("in"), camel("2fa")),
                         ("saleCreate", "SignIn", "in_", "n2fa"))
        self.assertEqual(literal("it's $5"), "'it\\'s \\$5'")

    def test_each_operation_is_a_method_with_named_parameters(self):
        from siliconie.http.application.dart_sdk import render

        doc = {"siliconie": "9.9", "audiences": [], "operations": [{
            "name": "shop.sale.create", "kind": "command", "audiences": ["manage"], "anonymous": False,
            "permission": "shop.sell", "description": "Ring up a sale.",
            "input": {"type": "object", "required": ["reference", "customer"], "properties": {
                "reference": {"type": "string"}, "customer": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                "note": {"type": "string", "default": ""}}},
            "output": {"type": "object"}}, {
            "name": "shop.sale.list", "kind": "query", "audiences": [], "anonymous": True, "permission": "",
            "input": {"type": "object"}, "output": {"type": "array", "items": {"type": "object"}}}]}
        text = render(doc)
        self.assertIn("      : shop = ShopOperations(call);", text)
        self.assertIn("  /// `shop.sale.create`: Ring up a sale.\n  Future<Map<String, dynamic>> saleCreate({\n"
                      "    required String reference,\n    required String? customer,\n    String? note,\n"
                      "    String $audience = 'manage',\n  }) async => ((await _call($audience, 'shop.sale.create', {\n"
                      "      'reference': reference,\n      'customer': customer,\n"
                      "      if (note != null) 'note': note,\n"
                      "    })) as Map).cast<String, dynamic>();", text)
        self.assertIn("Future<List<dynamic>> saleList({\n    String $audience = 'member',\n  }) async => "
                      "(await _call($audience, 'shop.sale.list', const <String, dynamic>{})) as List<dynamic>;", text)
        self.assertIn("  'shop.sale.list': (kind: 'query', audiences: <String>[], anonymous: true),", text)
        self.assertEqual(render(doc), text)

    def test_the_command_writes_dart(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "operations.dart"
            call_command("siliconie_sdk", dart=True, out=str(out), stdout=io.StringIO())
            text = out.read_text(encoding="utf-8")
            self.assertIn("class IdentityOperations {", text)
            self.assertIn("Future<Map<String, dynamic>> signInStart({", text)
            call_command("siliconie_sdk", dart=True, out=str(out), check=True, stdout=io.StringIO())
            with self.assertRaises(CommandError):
                call_command("siliconie_sdk", out=str(out), check=True, stdout=io.StringIO())
