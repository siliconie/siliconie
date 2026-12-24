"""Gemini's manifest: one AI provider, with the key a place may choose."""
from siliconie.kernel import CONTAINER, Manifest, SecretRef, Settings, Text

from . import __version__
from .infrastructure.provider import Gemini

settings = Settings("gemini", [
    SecretRef("api_key", default="secret://gemini/api_key", scope=CONTAINER,
              label="The secret holding the Gemini API key"),
    Text("model", default="gemini-2.5-flash", scope=CONTAINER, max_length=80,
         label="The Gemini model to use, such as gemini-2.5-flash"),
    Text("base_url", default="", scope=CONTAINER, max_length=200,
         label="Another address for the API, such as a gateway; empty for the usual one"),
])

manifest = Manifest(
    name="gemini",
    summary="Gemini, by Google, as an AI provider through the Gemini API, with a place's own key or the platform's.",
    tier="integration",
    categories=["data.ai"],
    tags=['google', 'rest'],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://ai.google.dev/gemini-api/docs"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "ai": ">=0.1,<0.2"},
    settings=settings,
    plugins=[Gemini],
)
