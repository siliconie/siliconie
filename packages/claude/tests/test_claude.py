from contextlib import ExitStack
from unittest import mock

from siliconie.ai.interface.api import Ask, NotSetUp, Unavailable
from siliconie.kernel import Request, execute
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests
from siliconie.claude.infrastructure import client
from siliconie.claude.infrastructure.provider import Claude

from support import ClaudeTestCase

OK = {'model': 'claude-opus-5-6', 'stop_reason': 'end_turn', 'content': [{'type': 'thinking', 'thinking': ''}, {'type': 'text', 'text': 'Habari'}], 'usage': {'input_tokens': 50, 'output_tokens': 4}}
REFUSED = {'model': 'claude-opus-5-6', 'stop_reason': 'refusal', 'content': [], 'usage': {'input_tokens': 50, 'output_tokens': 0}}
CUT = {'model': 'claude-opus-5-6', 'stop_reason': 'max_tokens', 'content': [{'type': 'text', 'text': 'Half'}], 'usage': {}}


class Layers(LayerTests):
    package = "siliconie.claude"


class ProviderTests(ClaudeTestCase):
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
            execute(Request(operation="kernel.secrets.set", input={"name": "claude/api_key", "value": "k-123"},
                            container=self.root.id), system=True)

    def answer(self):
        with system_context(self.root.id) as ctx:
            return Claude().answer(ctx, self.ask)

    def test_not_ready_without_a_key(self):
        with system_context(self.root.id) as ctx:
            self.assertFalse(Claude().ready(ctx))
        with self.assertRaises(NotSetUp):
            self.answer()
        self.assertEqual(self.sent, [])

    def test_sends_the_ask_and_reads_the_answer(self):
        self.keyed()
        out = self.answer()
        self.assertEqual((out.text, out.tokens_in, out.tokens_out, out.stop), ("Habari", 50, 4, "done"))
        url, body, headers = self.sent[0]
        self.assertEqual(url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(headers["x-api-key"], "k-123")
        self.assertEqual((body["system"], body["messages"][0]["content"], body["output_config"]["effort"], body["fallbacks"]), ("SYS", "PROMPT", "medium", "default"))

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
