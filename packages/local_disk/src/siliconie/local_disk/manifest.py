"""Local disk's manifest: one storage provider, keeping files in a folder on this server."""
from siliconie.kernel import Manifest

from . import __version__
from .infrastructure.disk import LocalDisk

manifest = Manifest(
    name="local_disk",
    summary="Keeps stored files in a folder on this server's own disk.",
    tier="integration",
    categories=["content.files"],
    tags=["disk"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3,<0.4", "storage": ">=0.1,<0.2"},
    plugins=[LocalDisk],
)
