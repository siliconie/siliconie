"""Media's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="media",
    summary="A place's media library on storage: folders, tags, alt text, and knowing where each file is used.",
    tier="supporting",
    categories=["content.media"],
    tags=["media-library", "images", "assets", "files"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "storage": ">=0.1,<0.2"},
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    events=[],
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    personal_data=[PersonalData("media.uploads", personal.export, personal.erase,
                                description="What someone uploaded to a place's media library")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the media library"),
                       manage.WRITE: _("Upload to the media library and organise it")},
)
