"""Search's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.ports import Source, Store
from .infrastructure.store import DjangoStore
from .interface import operations
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="search",
    summary="One search across everything a place keeps, showing each person only what they may see.",
    tier="supporting",
    categories=["data.search"],
    tags=["find", "index"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    commands=operations.OPERATIONS,
    permissions=operations.PERMISSIONS,
    contracts=[Store, Source],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", [operations.FIND, operations.ADMIN], label="Owner"),
        Role("manager", "manage", [operations.FIND], label="Manager"),
        Role("everyone", "member", [operations.PUBLIC], label="Everyone signed in"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={operations.FIND: _("Search what your roles let you see"),
                       operations.ADMIN: _("See what can be searched and rebuild the index"),
                       operations.PUBLIC: _("Search what is public")},
)
