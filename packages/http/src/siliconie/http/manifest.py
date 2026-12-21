"""The HTTP package's manifest. It declares no operations: it carries everyone else's."""
from siliconie.kernel import Manifest

from . import __version__
from .messages import MESSAGES

manifest = Manifest(
    messages=MESSAGES,
    name="http",
    summary="Every operation over one JSON endpoint, with browser sessions and a generated TypeScript SDK.",
    tier="supporting",
    categories=["foundation.runtime"],
    tags=["http", "rpc", "json", "sdk", "typescript", "dart", "csrf"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4"},
)
