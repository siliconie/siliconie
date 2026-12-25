"""Remittances' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, Role, Settings, Text

from . import __version__
from .application.events import EVENTS
from .application.ports import Basis, Places, Store
from .infrastructure.store import ContainerPlaces, DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("remittances", [
    Text("currency", default="TZS", scope=CONTAINER, permission=manage.RULES, label="The currency remitted"),
    Text("time_zone", default="Africa/Dar_es_Salaam", scope=CONTAINER, permission=manage.RULES,
         label="Time zone months are counted in"),
])

manifest = Manifest(
    name="remittances",
    summary="The share of its income a place sends up its hierarchy, from rules set above, confirmed when it arrives.",
    tier="supporting",
    categories=["finance.accounting"],
    tags=["remittances", "hierarchy", "dioceses", "branches", "franchises", "co-operatives"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("notifications", "siliconie.remittances.infrastructure.notices", ">=0.1,<0.2")],
    settings=settings,
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Basis, Places],
    plugins=[DjangoStore, ContainerPlaces],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("remittance_clerk", "manage", [manage.READ, manage.SEND], label="Sends remittances"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See remittances sent and received"),
                       manage.RULES: _("Set the remittance rules for places below"),
                       manage.SEND: _("Prepare and submit remittances"),
                       manage.ANSWER: _("Confirm or dispute remittances received")},
)
