"""Analytics' manifest: what people look at, search for and do, kept with their consent and turned into reports and
recommendations."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import PLATFORM, Choice, Integration, Manifest, Number, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Store
from .domain import entities as e
from .infrastructure.store import DjangoStore
from .interface import jobs, manage, member, platform, public
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("analytics", [
    Choice("default_consent", default=e.ANALYTICS, choices=e.CONSENTS, scope=PLATFORM,
           permission=platform.REPORT,
           label="What analytics may keep about signed-in people who have not chosen"),
    Number("raw_days", default=90, minimum=7, maximum=730, scope=PLATFORM, permission=platform.REPORT,
           label="Days raw events are kept before only the daily counts remain"),
    Number("key_version", default=1, minimum=1, maximum=1000, scope=PLATFORM, permission=platform.REPORT,
           label="Version of people's pseudonymous keys (raising it unlinks everyone's history)"),
])

manifest = Manifest(
    name="analytics",
    summary="What people look at, search for and do, kept with their consent, for reports and recommendations.",
    tier="domain",
    categories=["data.analytics", "data.reporting"],
    tags=["events", "reports", "recommendations", "consent", "experiments"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.7,<0.4", "container": ">=0.1,<0.2"},
    settings=settings,
    commands=[*public.OPERATIONS, *member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS, *jobs.OPERATIONS],
    permissions=[*public.PERMISSIONS, *member.PERMISSIONS, *manage.PERMISSIONS, *platform.PERMISSIONS,
                 *jobs.INTERNAL],
    events=EVENTS,
    contracts=[Store],
    plugins=[DjangoStore],
    integrations=[
        Integration("commerce", "siliconie.analytics.infrastructure.selling", ">=0.1.7,<0.2"),
        Integration("engagement", "siliconie.analytics.infrastructure.engaging", ">=0.1.6,<0.2"),
        Integration("subscriptions", "siliconie.analytics.infrastructure.subscribing", ">=0.1.2,<0.2"),
        Integration("surfacing", "siliconie.analytics.infrastructure.recommending", ">=0.1.5,<0.2"),
    ],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
        Role("analyst", "platform", platform.PERMISSIONS, label="Analyst"),
    ],
    personal_data=[PersonalData("analytics.events", personal.export, personal.erase,
                                description="What the person looked at, searched for and did, and their consent")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={public.COLLECT: _("Send what a browser saw"), public.LOOK: _("See what is popular"),
                       member.CONSENT: _("Choose how much analytics keeps about you"),
                       manage.REPORT: _("See the place's analytics"),
                       platform.REPORT: _("See the platform's analytics and export them"),
                       platform.EXPERIMENT: _("Run experiments")},
)
