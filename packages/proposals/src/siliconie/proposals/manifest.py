"""Proposals' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import SignOff, Store
from .domain.entities import PROPOSAL
from .infrastructure.store import LISTENERS, DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="proposals",
    summary="Suggest a change to a repository, review it, and take it in whole or in part, with credit.",
    tier="supporting",
    categories=["content.documents"],
    tags=["version-control", "review", "contributions", "credit"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.9,<0.4", "versions": ">=0.1.1,<0.2", "merging": ">=0.1,<0.2"},
    integrations=[
        Integration("approvals", "siliconie.proposals.infrastructure.signing", ">=0.1.1,<0.2",
                    implements={PROPOSAL: ["approvals.subject"]}),
        Integration("thread", "siliconie.proposals.infrastructure.talking", ">=0.1.5,<0.2",
                    implements={PROPOSAL: ["thread.subject"]}),
        Integration("notifications", "siliconie.proposals.infrastructure.notices", ">=0.1,<0.2"),
    ],
    types=[TypeSpec(PROPOSAL, summary="A suggested change to a repository")],
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    listeners=LISTENERS,
    contracts=[Store, SignOff],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    personal_data=[PersonalData("proposals.work", personal.export, personal.forget,
                                description="Proposals written, reviewed and decided, and credit for them")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's proposals"),
                       manage.PROPOSE: _("Suggest changes, and save to one's own suggestions"),
                       manage.REVIEW: _("Review proposals, and send them back"),
                       manage.ACCEPT: _("Accept and refuse proposals")},
)
