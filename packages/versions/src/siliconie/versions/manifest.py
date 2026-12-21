"""Versions' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role, TypeSpec

from . import __version__
from .application import erasing
from .application.events import EVENTS
from .application.ports import KIND, Files, Kind, Store
from .domain import entities as e
from .infrastructure.documents import Document
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="versions",
    summary="Structured content with a history: branches, revisions, comparing, restoring and named editions.",
    tier="supporting",
    categories=["content.documents"],
    tags=["version-control", "history", "branches", "revisions"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4"},
    integrations=[
        Integration("storage", "siliconie.versions.infrastructure.stored", ">=0.1.3,<0.2"),
        # Where links is installed, repositories and their items can be linked: "supports", "replaces" and the like.
        Integration("links", "siliconie.versions.infrastructure.linking", ">=0.1.0,<0.2",
                    implements={e.REPOSITORY: ["links.end"], e.ITEM: ["links.end"]}),
        # Where sharing is installed, managers can let strangers read one by a private link.
        Integration("sharing", "siliconie.versions.infrastructure.sharing", ">=0.1.0,<0.2",
                    implements={e.REPOSITORY: ["sharing.subject"], e.ITEM: ["sharing.subject"]}),
    ],
    types=[
        TypeSpec(e.REPOSITORY, abstract=True, hooks=KIND, summary="A tree of items with a history"),
        TypeSpec(e.DOCUMENT, extends=e.REPOSITORY, parent_version=1, summary="A document in sections"),
        TypeSpec(e.ITEM, summary="One item of a repository, through every revision"),
    ],
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    events=EVENTS,
    contracts=[Store, Kind, Files],
    plugins=[DjangoStore, Document],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    personal_data=[PersonalData("versions.revisions", erasing.export, erasing.forget,
                                description="Which revisions the person saved")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's repositories and their history"),
                       manage.WRITE: _("Save changes and start branches"),
                       manage.MANAGE: _("Protect and close branches, name editions, erase and archive")},
)
