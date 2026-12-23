"""Cases' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Integration, Json, Manifest, PersonalData, Role, Settings, TypeSpec

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store, Subject
from .domain.entities import CASE
from .domain.rules import DEFAULT_TARGETS
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("cases", [
    Json("targets", default=DEFAULT_TARGETS, scope=CONTAINER, permission=manage.CONFIGURE,
         label="Hours to respond and to resolve, by priority: {\"urgent\": [1, 4], \"high\": [4, 8], …}"),
    Json("escalate_to", default=[], scope=CONTAINER, permission=manage.CONFIGURE,
         label="The members told when a case is escalated: a list of their ids"),
    Json("categories", default=[], scope=CONTAINER, permission=manage.CONFIGURE,
         label="The categories this place offers, such as [\"billing\", \"delivery\"]"),
    Bool("members_may_raise", default=True, scope=CONTAINER, permission=manage.CONFIGURE,
         label="Members of the place may raise cases with it themselves"),
    Bool("contact_form", default=False, scope=CONTAINER, permission=manage.CONFIGURE,
         label="Anyone may write to the place through its public contact form; each message becomes a case"),
])

manifest = Manifest(
    name="cases",
    summary="Tickets about anything: priority, who handles them, time targets, escalation and confidential cases.",
    tier="supporting",
    categories=["customers.support", "people.hr"],
    tags=["tickets", "helpdesk", "sla", "escalation", "complaints"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    integrations=[
        Integration("notifications", "siliconie.cases.infrastructure.notices", ">=0.1,<0.2"),
        Integration("thread", "siliconie.cases.infrastructure.talking", ">=0.1.5,<0.2",
                    implements={CASE: ["thread.subject"]}),
    ],
    types=[TypeSpec(CASE, summary="Something a place has to deal with and close")],
    commands=[*manage.OPERATIONS, *member.OPERATIONS, *jobs.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS, *jobs.INTERNAL, public.WRITE_IN],
    settings=settings,
    events=EVENTS,
    contracts=[Store, Subject],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", [manage.READ, manage.WRITE], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("cases.raised", personal.export, personal.erase,
                                description="Cases the person raised, and notes they wrote on cases")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.READ: _("See the place's cases"),
                       manage.WRITE: _("Handle cases"),
                       "cases.confidential": _("See confidential cases"),
                       manage.CONFIGURE: _("Set targets, categories and who cases are escalated to"),
                       member.RAISE: _("Raise their own cases with a place"),
                       public.WRITE_IN: _("Write to a place through its contact form")},
)
