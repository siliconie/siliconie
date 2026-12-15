"""Documents' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role, TypeSpec

from . import __version__
from .application.ports import Store
from .domain import entities as e
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="documents",
    summary="Numbered documents a place issues about its work: proof of delivery, delivery notes, with files.",
    tier="supporting",
    categories=["content.documents"],
    tags=["numbering", "proof-of-delivery", "attachments"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "storage": ">=0.1.2,<0.2"},
    types=[
        TypeSpec(e.DOCUMENT, abstract=True, summary="Something a place issues and numbers"),
        TypeSpec(e.PROOF_OF_DELIVERY, extends=e.DOCUMENT, parent_version=1,
                 summary="Who received what, when, with a code or a picture"),
        TypeSpec(e.DELIVERY_NOTE, extends=e.DOCUMENT, parent_version=1, summary="What goes with goods on their way"),
    ],
    commands=manage.OPERATIONS,
    permissions=manage.PERMISSIONS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the documents the place issued"),
                       manage.VOID: _("Void documents issued by mistake")},
)
