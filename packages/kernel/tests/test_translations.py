import re
from pathlib import Path

from django.test import SimpleTestCase

from siliconie.kernel import Forbidden, NotFound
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
