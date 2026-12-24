"""ChatGPT (OpenAI) as an AI provider for siliconie ai."""
from __future__ import annotations

from typing import Any

from siliconie.ai.interface.api import Answer, Ask, NotSetUp, Provider, Unavailable
from siliconie.kernel import plugin

from ..application.accounts import account_for
from ..domain import rules
from . import client


@plugin("openai")
class OpenAI(Provider):
    label = "ChatGPT (OpenAI)"

    def ready(self, ctx: Any) -> bool:
        return account_for(ctx) is not None

    def answer(self, ctx: Any, ask: Ask) -> Answer:
        account = account_for(ctx)
        if account is None:
            raise NotSetUp()
        url, headers, body = rules.call(account, ask)
        status, data = client.request(url, body, headers)
        if status in (401, 403):
            raise NotSetUp()  # the key was refused: try the next provider
        if status != 200 or not isinstance(data, dict):
            raise Unavailable(rules.why(status, data))
        text, model, tokens_in, tokens_out, stop = rules.read(data)
        return Answer(text, model=model or account.model, tokens_in=tokens_in, tokens_out=tokens_out, stop=stop)
