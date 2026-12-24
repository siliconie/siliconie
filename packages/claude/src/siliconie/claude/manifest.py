"""Claude's manifest: one AI provider, with the key a place may choose."""
from siliconie.kernel import CONTAINER, Choice, Manifest, SecretRef, Settings, Text

from . import __version__
from .infrastructure.provider import Claude

settings = Settings("claude", [
    SecretRef("api_key", default="secret://claude/api_key", scope=CONTAINER,
              label="The secret holding the Claude API key"),
    Text("model", default="claude-opus-5-6", scope=CONTAINER, max_length=80,
         label="The Claude model to use, such as claude-opus-5-6 or the cheaper claude-sonnet-5-6"),
    Choice("effort", default="medium", choices=("low", "medium", "high"), scope=CONTAINER,
           label="How hard Claude thinks before answering: low is faster and cheaper"),
    Text("base_url", default="", scope=CONTAINER, max_length=200,
         label="Another address for the API, such as a gateway; empty for the usual one"),
])

manifest = Manifest(
    name="claude",
    summary="Claude, by Anthropic, as an AI provider: a place's own key or the platform's, Claude Opus 5.6 by default.",
    tier="integration",
    categories=["data.ai"],
    tags=['anthropic', 'rest'],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues",
           "docs": "https://platform.claude.com/docs"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "ai": ">=0.1,<0.2"},
    settings=settings,
    plugins=[Claude],
)
