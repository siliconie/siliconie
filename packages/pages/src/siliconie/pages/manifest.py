"""Pages' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, Role, TypeSpec

from . import __version__
from .application.events import EVENTS
from .application.ports import Pictures, Store
from .domain import entities as e
from .infrastructure.kind import SiteKind
from .infrastructure.store import DjangoStore
from .interface import manage, public
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="pages",
    summary="A place's website pages, written with a full history in versions, with a menu, published when ready.",
    tier="supporting",
    categories=["content.publishing"],
    tags=["website", "cms", "pages", "menus"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "versions": ">=0.1.4,<0.2"},
    integrations=[Integration("media", "siliconie.pages.infrastructure.pictures", ">=0.1,<0.2"),
                  Integration("templates", "siliconie.pages.infrastructure.templating", ">=0.1,<0.2")],
    types=[TypeSpec(e.KIND, extends="versions.repository", parent_version=1, summary="A place's website")],
    commands=[*manage.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, public.VIEW],
    events=EVENTS,
    contracts=[Store, Pictures],
    plugins=[DjangoStore, SiteKind],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("editor", "manage", [manage.READ, manage.WRITE], label="Website editor"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the website's drafts and history"),
                       manage.WRITE: _("Write the website's pages"),
                       manage.PUBLISH: _("Publish the website or take it offline"),
                       public.VIEW: _("Read a place's website")},
)
