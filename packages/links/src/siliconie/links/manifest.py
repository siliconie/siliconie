"""Links' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import End, Kind, Store
from .infrastructure.kinds import KINDS
from .infrastructure.store import DjangoStore
from .interface import member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="links",
    summary='Typed links between things, such as "supports" or "replaces", suggested and decided, and the map of them.',
    tier="supporting",
    categories=["content.documents"],
    tags=["links", "relations", "knowledge-graph", "references"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.9,<0.4"},
    commands=member.OPERATIONS,
    permissions=member.PERMISSIONS,
    events=EVENTS,
    contracts=[Store, End, Kind],
    plugins=[DjangoStore, *KINDS],
    roles=[Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in")],
    personal_data=[PersonalData("links.links", personal.export, personal.forget,
                                description="Links the person made or decided")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={member.USE: _("Link things they may see, and suggest links")},
)
