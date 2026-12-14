"""Actor's manifest: the base type of everyone and everything that acts, the kinds every platform has (person
and organisation, and service until it has a package of its own), and the hooks every kind supplies."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role, TypeSpec

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.kinds import PLUGINS as KINDS, ActorKind
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import operations
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="actor",
    summary="Anyone or anything that acts: the actor base, its handles, and the person and organisation kinds.",
    tier="core",
    categories=["foundation.identity"],
    tags=["actors", "handles", "profiles"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.4,<0.4"},
    types=[
        TypeSpec("actor", abstract=True, hooks="actor.kind", summary="Anyone or anything that acts"),
        TypeSpec("person", extends="actor", parent_version=1, summary="A human who signs in"),
        TypeSpec("organisation", extends="actor", parent_version=1,
                 summary="A place or body acting as itself; people act for it"),
        TypeSpec("service", extends="actor", parent_version=1,
                 summary="A machine account acting through keys (here until it has its own package)"),
    ],
    contracts=[Store, ActorKind],
    plugins=[DjangoStore, *KINDS],
    commands=operations.OPERATIONS,
    events=EVENTS,
    permissions=operations.PERMISSIONS,
    roles=[
        Role("member", "member", [operations.READ], label="Member"),
        Role("owner", "manage", [operations.READ], label="Owner"),
        Role("super_admin", "platform", operations.PERMISSIONS, label="Super administrator"),
        Role("support", "platform", [operations.READ, operations.LIST], label="Support"),
    ],
    personal_data=[PersonalData("actor.actor", personal.export, personal.erase,
                                "Name, handle, picture and status, and what the actor's kind adds")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        operations.READ: _("See actors' names, handles and pictures, and search for them"),
        operations.LIST: _("List every actor on the platform"),
        operations.MANAGE: _("Archive and restore actors"),
    },
)
