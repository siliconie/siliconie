from contextlib import ExitStack
from unittest import mock

from siliconie.ai.interface.api import Ask, NotSetUp, Unavailable
from siliconie.kernel import Request, execute
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests
from siliconie.gemini.infrastructure import client
from siliconie.gemini.infrastructure.provider import Gemini

from support import GeminiTestCase

OK = {'modelVersion': 'gemini-2.5-flash', 'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': 'Habari'}]}}], 'usageMetadata': {'promptTokenCount': 50, 'candidatesTokenCount': 4}}
REFUSED = {'promptFeedback': {'blockReason': 'SAFETY'}}
CUT = {'candidates': [{'finishReason': 'MAX_TOKENS', 'content': {'parts': [{'text': 'Half'}]}}]}


class Layers(LayerTests):
    package = "siliconie.gemini"


class ProviderTests(GeminiTestCase):
    def setUp(self):
        super().setUp()
        self.sent, self.reply = [], (200, OK)
        stack = ExitStack()
        stack.enter_context(mock.patch.object(client, "request", self.fake))
        self.addCleanup(stack.close)
        self.ask = Ask(system="SYS", prompt="PROMPT", max_tokens=500)

    def fake(self, url, body, headers):
        self.sent.append((url, body, headers))
        return self.reply

    def keyed(self):
        with self.captureOnCommitCallbacks(execute=True):
            execute(Request(operation="kernel.secrets.set", input={"name": "gemini/api_key", "value": "k-123"},
                            container=self.root.id), system=True)

    def answer(self):
        with system_context(self.root.id) as ctx:
            return Gemini().answer(ctx, self.ask)

    def test_not_ready_without_a_key(self):
        with system_context(self.root.id) as ctx:
            self.assertFalse(Gemini().ready(ctx))
        with self.assertRaises(NotSetUp):
            self.answer()
        self.assertEqual(self.sent, [])

    def test_sends_the_ask_and_reads_the_answer(self):
        self.keyed()
        out = self.answer()
        self.assertEqual((out.text, out.tokens_in, out.tokens_out, out.stop), ("Habari", 50, 4, "done"))
        url, body, headers = self.sent[0]
        self.assertEqual(url, "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent")
        self.assertEqual(headers["x-goog-api-key"], "k-123")
        self.assertEqual((body["systemInstruction"]["parts"][0]["text"], body["contents"][0]["parts"][0]["text"]), ("SYS", "PROMPT"))

    def test_refusals_cut_offs_and_failures(self):
        self.keyed()
        self.reply = (200, REFUSED)
        self.assertEqual((self.answer().stop, self.answer().text), ("refused", ""))
        self.reply = (200, CUT)
        self.assertEqual((self.answer().stop, self.answer().text), ("cut_off", "Half"))
        self.reply = (429, {"error": {"message": "slow down"}})
        with self.assertRaises(Unavailable) as busy:
            self.answer()
        self.assertIn("429", str(busy.exception))
        self.assertNotIn("k-123", str(busy.exception))
        self.reply = (0, "timed out")
        with self.assertRaises(Unavailable):
            self.answer()
        self.reply = (401, {"error": {"message": "bad key"}})
        with self.assertRaises(NotSetUp):
            self.answer()



class Pictures(ProviderTests):
    def test_pictures_go_first_as_base64(self):
        import base64
        self.keyed()
        self.ask = Ask(system="SYS", prompt="Read it", max_tokens=500, images=(("image/png", b"PNGDATA"),))
        self.answer()
        _, body, _ = self.sent[0]
        sent = str(body)
        self.assertIn(base64.b64encode(b"PNGDATA").decode("ascii"), sent)
        self.assertIn("image/png", sent)
        self.assertIn("Read it", sent)
        self.assertLess(sent.index(base64.b64encode(b"PNGDATA").decode("ascii")), sent.index("Read it"))
