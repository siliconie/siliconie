import re
from pathlib import Path

from django.test import SimpleTestCase

from siliconie.kernel import ConfigurationError, Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import KernelTestCase

KERNEL = Path(__import__("siliconie.kernel", fromlist=["x"]).__file__).parent


class Catalogue(SimpleTestCase):
    def test_every_message_has_a_swahili_translation(self):
        source = "".join(p.read_text(encoding="utf-8") for p in KERNEL.rglob("*.py"))
        messages = set(re.findall(r'\b_\("([^"]*)"\)', source))
        po = (KERNEL / "locale/sw/LC_MESSAGES/django.po").read_text(encoding="utf-8")
        translated = set(re.findall(r'^msgid "(.+)"$', po, re.M))
        self.assertTrue(messages)
        self.assertEqual(messages - translated, set())


class ErrorLanguage(KernelTestCase):
    def test_errors_are_written_in_the_callers_language(self):
        err = Forbidden()
        self.assertEqual(err.to_dict()["error"]["message"], "You are not allowed to do this.")
        self.assertEqual(err.to_dict(locale="sw")["error"]["message"], "Huruhusiwi kufanya hivi.")
        self.assertEqual(err.to_dict(locale="fr")["error"]["message"], "You are not allowed to do this.")
        self.assertEqual(err.to_dict(locale="sw")["error"]["code"], "forbidden")

    def test_the_pipeline_remembers_the_language_asked_for(self):
        from siliconie.kernel import Credentials, Request, execute

        org = self.directory.add()
        with self.assertRaises(NotFound) as caught:
            execute(Request(operation="no.such", input={}, container=org.id, credentials=Credentials({}, ""),
                            locale="sw"))
        self.assertEqual(caught.exception.to_dict()["error"]["message"], "Operesheni hii haipo.")
        self.assertEqual(str(caught.exception), "No such operation.")


class Explained(KernelTestCase):
    """Packages explain their codes in their manifests; an error raised with only a code still has words."""

    def setUp(self):
        from siliconie.kernel import errors

        self.errors = errors
        self.saved = dict(errors.messages), dict(errors.field_messages)
        errors.explain(errors.messages, "sample", {"sample_taken": "This sample is taken."})

    def tearDown(self):
        self.errors.messages.clear()
        self.errors.messages.update(self.saved[0])
        self.errors.field_messages.clear()
        self.errors.field_messages.update(self.saved[1])

    def test_a_code_alone_gets_its_packages_message(self):
        self.assertEqual(Conflict(code="sample_taken").to_dict()["error"]["message"], "This sample is taken.")
        self.assertEqual(str(Conflict(code="sample_taken")), "This sample is taken.")
        # a message given where the error is raised still wins, and unknown codes keep the class's own
        self.assertEqual(Conflict("Given.", code="sample_taken").to_dict()["error"]["message"], "Given.")
        self.assertEqual(Conflict(code="nobody_knows").to_dict()["error"]["message"],
                         "This conflicts with the current state.")

    def test_each_refused_field_is_explained_in_the_callers_language(self):
        body = Invalid(fields={"name": "required", "size": "very odd", "x": "no_such_code"}).to_dict()["error"]
        self.assertEqual(body["fields"], {"name": "required", "size": "very odd", "x": "no_such_code"})
        self.assertEqual(body["field_messages"], {"name": "This is required.", "size": "very odd",
                                                  "x": "This value is not valid."})
        sw = Invalid(fields={"name": "required"}).to_dict(locale="sw")["error"]
        self.assertEqual(sw["field_messages"], {"name": "Hii inahitajika."})

    def test_two_packages_cannot_explain_a_code_differently(self):
        self.errors.explain(self.errors.messages, "other", {"sample_taken": "This sample is taken."})
        with self.assertRaises(ConfigurationError):
            self.errors.explain(self.errors.messages, "other", {"sample_taken": "Something else."})
