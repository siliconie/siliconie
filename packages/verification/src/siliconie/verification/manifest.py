"""Verification's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import PLATFORM, Integration, Manifest, Number, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, platform
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("verification", [
    Number("remind_days", default=30, minimum=0, maximum=365, scope=PLATFORM,
           label="Days before a verification ends to remind whoever made it"),
])

manifest = Manifest(
    name="verification",
    summary="Places and people prove who they are: claims with evidence, decided by platform staff, with expiry.",
    tier="supporting",
    categories=["compliance.legal"],
    tags=["kyc", "kyb", "identity-verification", "due-diligence"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "storage": ">=0.1.2,<0.2"},
    integrations=[Integration("notifications", "siliconie.verification.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *platform.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *platform.PERMISSIONS, *jobs.INTERNAL],
    settings=settings,
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("super_admin", "platform", platform.PERMISSIONS, label="Super administrator"),
    ],
    personal_data=[PersonalData("verification.mine", personal.export, personal.erase,
                                description="Claims a person made about themself, such as their ID")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's verification claims"),
                       manage.WRITE: _("Make claims for the place to be verified"),
                       member.OWN: _("Make claims about yourself, and see places' standing"),
                       platform.REVIEW: _("Decide verification claims"),
                       jobs.REMIND: _("Remind before a verification ends")},
)
