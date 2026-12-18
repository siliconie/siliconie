"""Surfacing's manifest: how people find things. Listings of what other packages own, shown in the marketplace,
places' shop pages and communities; one search; ranking; feeds; collections and featured slots."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Manifest, Number, PersonalData, Role, Settings, TypeSpec

from . import __version__
from .application import personal
from .application.events import ALL as EVENTS
from .application.ports import Recommender, SourceType, Space, Store
from .infrastructure import engaging, spaces
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, platform, public
from .messages import FIELD_MESSAGES, MESSAGES


def _weight(name: str, default: int, label: str) -> Number:
    return Number(f"weight_{name}", default=default, minimum=0, maximum=100, scope=CONTAINER,
                  permission="kernel.settings.change", label=label)


settings = Settings("surfacing", [
    Bool("auto_list", default=True, scope=CONTAINER, permission=manage.LIST,
         label="List things in the place's shop as soon as they are published"),
    Bool("auto_marketplace", default=False, scope=CONTAINER, permission=manage.LIST,
         label="Also show them in the marketplace"),
    _weight("text", 50, "How much matching the words counts in search"),
    _weight("fresh", 15, "How much being new counts"),
    _weight("engagement", 15, "How much likes, saves, shares and ratings count"),
    _weight("views", 5, "How much being opened often counts"),
    _weight("available", 10, "How much being available now counts"),
    _weight("promoted", 30, "How much a featured slot counts"),
    Number("fresh_days", default=14, minimum=1, maximum=365, scope=CONTAINER,
           permission="kernel.settings.change", label="After this many days, being new counts half"),
])

manifest = Manifest(
    name="surfacing",
    summary="How people find things: listings in spaces, one search, ranking, feeds, collections and featured slots.",
    tier="domain",
    categories=["data.search", "commerce.catalogue"],
    tags=["marketplace", "listings", "storefronts", "feeds", "ranking", "tz"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2",
              "authority": ">=0.1,<0.2", "storage": ">=0.1.1,<0.2", "engagement": ">=0.1.6,<0.2",
              "geo": ">=0.1,<0.2"},
    types=[TypeSpec("surfacing.listing", summary="A thing shown in a space"),
           TypeSpec("surfacing.storefront", summary="A place's shop page")],
    implements={"surfacing.listing": ["engagement.target"], "surfacing.storefront": ["engagement.target"]},
    commands=[*manage.OPERATIONS, *platform.OPERATIONS, *public.OPERATIONS, *jobs.OPERATIONS],
    events=EVENTS,
    listeners=[*engaging.LISTENERS],
    permissions=[*manage.PERMISSIONS, *platform.PERMISSIONS, public.LOOK, *jobs.INTERNAL],
    settings=settings,
    contracts=[Store, SourceType, Space, Recommender],
    plugins=[DjangoStore, *spaces.PLUGINS, *engaging.PLUGINS],
    # Where inventory is installed, its items are listed.
    integrations=[Integration("inventory", "siliconie.surfacing.infrastructure.items", ">=0.1.4,<0.2",
                              implements={"inventory.item": ["surfacing.source"]}),
                  Integration("subscriptions", "siliconie.surfacing.infrastructure.plans", ">=0.1.2,<0.2",
                              implements={"subscriptions.plan": ["surfacing.source"]})],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("curator", "platform", platform.PERMISSIONS, label="Curator"),
    ],
    personal_data=[PersonalData("surfacing.listings", personal.export, personal.erase,
                                description="Listings the person made, by name")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        manage.LIST: _("List the place's things, and run its shop page and collections"),
        platform.CURATE: _("Feature listings, make the platform's collections and take listings down"),
        public.LOOK: _("Search and look at listings"),
    },
)
