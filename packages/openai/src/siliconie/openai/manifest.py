"""ChatGPT (OpenAI)'s manifest: one AI provider, with the key a place may choose."""
from siliconie.kernel import CONTAINER, Manifest, SecretRef, Settings, Text

from . import __version__
from .infrastructure.provider import OpenAI

settings = Settings("openai", [
    SecretRef("api_key", default="secret://openai/api_key", scope=CONTAINER,
              label="The secret holding the ChatGPT (OpenAI) API key"),
    Text("model", default="gpt-5", scope=CONTAINER, max_length=80,
         label="The OpenAI model to use, such as gpt-5"),
    Text("base_url", default="", scope=CONTAINER, max_length=200,
         label="Another address for the API, such as a gateway; empty for the usual one"),
])

manifest = Manifest(
    name="openai",
    summary="OpenAI's GPT models, the ones behind ChatGPT, as an AI provider, with a place's own key or the platform's.",
    tier="integration",
    categories=["data.ai"],
    tags=['chatgpt', 'rest'],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://platform.openai.com/docs"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "ai": ">=0.1,<0.2"},
    settings=settings,
    plugins=[OpenAI],
)
