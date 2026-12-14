"""Storage's manifest: files kept for people and places, in the storage providers installed."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, PLATFORM, Json, Manifest, Number, PersonalData, Role, Settings, Text

from . import __version__
from .application import events, personal
from .application.ports import Provider, Store
from .infrastructure.bridge import Links
from .infrastructure.store import DjangoStore
from .interface import manage, member, platform
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("storage", [
    Json("providers", default=[], scope=CONTAINER, permission=manage.LIMITS,
         label='Which providers keep new files, in the order they are tried, such as ["s3_store", "local_disk"]. '
               "Empty: every provider installed."),
    Number("max_size", default=25, minimum=1, maximum=5120, scope=CONTAINER, permission=manage.LIMITS,
           label="The largest file kept, in megabytes."),
    Json("types", default=[], scope=CONTAINER, permission=manage.LIMITS,
         label='The file types kept, such as ["image/*", "application/pdf"]. Empty: any type.'),
    Json("purposes", default={}, scope=CONTAINER, permission=manage.LIMITS,
         label='Limits for particular uses, in place of the ones above and of the defaults their packages give, '
               'such as {"thread.video": {"max_size": 200, "types": ["video/*"]}}. A name covers the uses it '
               'starts: "thread" is every attachment in conversations.'),
    Text("link_root", default="/api/v1/files", scope=PLATFORM, max_length=200,
         label="Where the platform serves file bytes: the path the HTTP package's /files is mounted at."),
])

manifest = Manifest(
    name="storage",
    summary="Files kept for people and places, in whichever storage providers are installed: disk, S3 and more.",
    tier="supporting",
    categories=["content.files"],
    tags=["uploads"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.5,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS],
    events=events.ALL,
    listeners=personal.LISTENERS,
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, manage.LIMITS, *platform.PERMISSIONS,
                 *manage.INTERNAL],
    settings=settings,
    contracts=[Store, Provider],
    plugins=[DjangoStore, Links],
    personal_data=[
        PersonalData("storage.files", personal.export, personal.erase,
                     "The files a person uploaded: their names, types and sizes, and the files themselves."),
    ],
    roles=[
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        member.OWN: _("Upload files, and use the ones you uploaded"),
        manage.FILES: _("See and delete every file kept here"),
        manage.LIMITS: _("Choose where files are kept here, how large they may be and of what types"),
        platform.PROVIDERS: _("See the storage providers, and whether they are set up"),
        platform.TEST: _("Test a storage provider"),
    },
)
