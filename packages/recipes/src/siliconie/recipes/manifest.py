"""Recipes' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Manifest, Number, Role, Settings

from . import __version__
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("recipes", [
    Number("round_prices_to", default=100, scope=CONTAINER, permission=manage.WRITE, minimum=0, maximum=100000,
           label="Suggested prices are rounded up to this (0: to the cent)"),
])

manifest = Manifest(
    name="recipes",
    summary="Recipes with their ingredients and costs, margins at their price, the price for a margin, and a menu.",
    tier="supporting",
    categories=["sectors.hospitality"],
    tags=["recipes", "costing", "margins", "menus", "restaurants", "bakeries", "catering"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    settings=settings,
    commands=[*manage.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, public.VIEW],
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("chef", "manage", manage.PERMISSIONS, label="Chef"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See recipes and what they cost"),
                       manage.WRITE: _("Write recipes and their costs"),
                       public.VIEW: _("Read a place's menu")},
)
