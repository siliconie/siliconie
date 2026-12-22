"""Contacts' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Integration, Manifest, PersonalData, Role, Settings, Text, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .domain.entities import CONTACT
from .infrastructure.store import DjangoStore
from .interface import manage
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("contacts", [
    Text("calling_code", default="", scope=CONTAINER, max_length=4, permission=manage.WRITE,
         label="The country calling code for phone numbers typed without one, such as 255: 0712 345 678 is kept "
               "as +255712345678. Empty: such numbers are refused."),
])

manifest = Manifest(
    name="contacts",
    summary="The people and organisations a place deals with, whether or not they use the platform: an address book.",
    tier="supporting",
    categories=["customers.crm"],
    tags=["contacts", "address-book", "organisations", "dedupe"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[Integration("activities", "siliconie.contacts.infrastructure.activities", ">=0.1,<0.2",
                              implements={CONTACT: ["activities.subject"]}),
                  Integration("cases", "siliconie.contacts.infrastructure.cases", ">=0.1,<0.2",
                              implements={CONTACT: ["cases.subject"]}),
                  Integration("pipelines", "siliconie.contacts.infrastructure.pipelines", ">=0.1,<0.2",
                              implements={CONTACT: ["pipelines.subject"]})],
    types=[TypeSpec(CONTACT, summary="A person or organisation a place deals with")],
    commands=[*manage.OPERATIONS],
    permissions=[*manage.PERMISSIONS],
    settings=settings,
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    personal_data=[PersonalData("contacts.linked", personal.export, personal.erase,
                                description="Contacts places keep that are linked to the person's account")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's contacts"),
                       manage.WRITE: _("Keep and change the place's contacts")},
)
