"""Admissions' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Integration, Manifest, PersonalData, Role

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="admissions",
    summary="Intakes a school or college opens, applications to them, and offers, places taken and admitting.",
    tier="supporting",
    categories=["sectors.education"],
    tags=["admissions", "intake", "application", "applicant", "offer", "waiting-list", "school", "college"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2",
              "academics": ">=0.1,<0.2"},
    integrations=[Integration("notifications", "siliconie.admissions.infrastructure.notices", ">=0.1,<0.2")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("registrar", "manage", manage.PERMISSIONS, label="Registrar"),
        Role("admissions_officer", "manage", [manage.READ, manage.DECIDE], label="Admissions officer"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("admissions.applications", personal.export, personal.erase,
                                description="Applications someone sent, or that are about them")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See intakes and applications"),
                       manage.WRITE: _("Open, change and close intakes"),
                       manage.DECIDE: _("Review applications, offer places, turn them down and admit"),
                       member.APPLY: _("Apply, and answer an offer")},
)
