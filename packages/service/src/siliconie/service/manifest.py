"""Service's manifest: the root wiring that brings its four layers together."""
from siliconie.kernel import CONTAINER, Duration, Manifest, Role, Settings, TypeSpec

from . import __version__
from .messages import FIELD_MESSAGES, MESSAGES
from .application.events import ALL as EVENTS
from .application.kinds import PLUGINS as KINDS
from .application.ports import Store
from .application.signing import PLUGINS as SIGNING
from .infrastructure.store import DjangoStore
from .interface import manage

settings = Settings("service", [
    Duration("key.max_lifetime", default="365d", minimum="1d", maximum="3650d", scope=CONTAINER,
             label="Longest an API key may last"),
])

LINKS = {"source": "https://github.com/siliconie/siliconie", "issues": "https://github.com/siliconie/siliconie/issues"}

manifest = Manifest(
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    name="service",
    summary="Service accounts: machine actors of a place that act through API keys with scopes.",
    tier="supporting",
    categories=["foundation.identity"],
    tags=["api-keys", "machine-accounts", "integrations"],
    links=LINKS,
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "actor": ">=0.1.3,<0.2", "identity": ">=0.1.5,<0.2"},
    contracts=[Store],
    plugins=[DjangoStore, *KINDS, *SIGNING],
    types=[TypeSpec("service", extends="actor", parent_version=1, summary="A machine account acting through keys")],
    commands=manage.OPERATIONS,
    events=EVENTS,
    permissions=manage.PERMISSIONS,
    settings=settings,
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ], label="Manager"),
    ],
)
