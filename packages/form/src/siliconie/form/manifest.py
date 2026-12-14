"""Form's manifest: forms with sections, conditional questions and published versions; answers; insights."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, PersonalData, Relation, Role, TypeSpec

from . import __version__
from .application import events, personal
from .application.ports import Collector, Store
from .infrastructure.requirement import ApplicationForm
from .infrastructure.store import DjangoStore
from .interface import member, public
from .interface.member import ANSWERS_MANAGE, ANSWERS_READ, CREATE, LIST, MANAGE, READ, RESOURCE
from .messages import FIELD_MESSAGES, MESSAGES

LINKS = {"source": "https://github.com/siliconie/siliconie", "issues": "https://github.com/siliconie/siliconie/issues"}

manifest = Manifest(
    name="form",
    summary="Forms and surveys: build, publish, collect answers, and see what they say.",
    tier="domain",
    categories=["work.forms", "data.reporting"],
    tags=["surveys", "questionnaires", "insights", "csv"],
    links=LINKS,
    version=__version__,
    types=[TypeSpec("form.response", summary="One person's answers to a form")],
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.4,<0.2",
              "authority": ">=0.1,<0.2", "storage": ">=0.1,<0.2"},
    commands=[*member.OPERATIONS, *public.OPERATIONS],
    events=events.ALL,
    permissions=[*member.PERMISSIONS, *public.PERMISSIONS],
    contracts=[Store, Collector],
    plugins=[DjangoStore, ApplicationForm],
    relations=[
        Relation(RESOURCE, "owner", [READ, MANAGE, ANSWERS_READ, ANSWERS_MANAGE]),
        Relation(RESOURCE, "collaborator", [READ, MANAGE, ANSWERS_READ]),
    ],
    personal_data=[
        PersonalData("form.answers", personal.export_answers, personal.erase_answers,
                     "The answers a person gave to forms."),
        PersonalData("form.forms", personal.export_forms, personal.erase_forms,
                     "The forms a person made. Erasing keeps the forms and forgets who made them."),
    ],
    roles=[
        Role("member", "member", [CREATE, LIST], label="Member"),
        Role("manager", "manage", [CREATE, LIST, READ, ANSWERS_READ], label="Manager"),
        Role("owner", "manage", member.PERMISSIONS, label="Owner"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={
        CREATE: _("Make forms"),
        LIST: _("See the list of forms"),
        READ: _("Open any form"),
        MANAGE: _("Change, publish and close any form"),
        ANSWERS_READ: _("Read the answers to any form"),
        ANSWERS_MANAGE: _("Delete answers to any form"),
    },
)
