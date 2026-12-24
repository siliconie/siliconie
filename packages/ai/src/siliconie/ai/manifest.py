"""AI's manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import CONTAINER, Bool, Json, Manifest, Number, PersonalData, Role, Settings

from . import __version__
from .application import personal
from .application.events import EVENTS
from .application.ports import Provider, Store
from .domain import entities as e
from .infrastructure.store import DjangoStore
from .interface import manage, member
from .messages import FIELD_MESSAGES, MESSAGES

settings = Settings("ai", [
    Bool("enabled", default=False, scope=CONTAINER, permission=manage.SETUP,
         label="AI help is switched on in this place"),
    Json("tasks", default=list(e.TASKS), scope=CONTAINER, permission=manage.SETUP,
         label="The tasks AI may help with here: write, summarise, translate, rewrite, classify"),
    Json("providers", default=[], scope=CONTAINER, permission=manage.SETUP,
         label="The AI providers asked first here, in order, such as [\"claude\", \"gemini\"]"),
    Number("person_hourly", default=20, minimum=1, maximum=1000, scope=CONTAINER, permission=manage.SETUP,
           label="How many times a person may ask in an hour"),
    Number("place_monthly", default=2000, minimum=1, maximum=1_000_000, scope=CONTAINER, permission=manage.SETUP,
           label="How many requests the place may make in a month"),
    Number("max_tokens", default=4000, minimum=256, maximum=16000, scope=CONTAINER, permission=manage.SETUP,
           label="The longest answer a provider may write, in tokens"),
])

manifest = Manifest(
    name="ai",
    summary="AI help for any package: providers plug in, people agree first, and nothing changes until a person "
            "applies it.",
    tier="supporting",
    categories=["data.ai", "compliance.consent"],
    tags=["assistant", "llm", "drafts"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.8,<0.2"},
    settings=settings,
    commands=[*manage.OPERATIONS, *member.OPERATIONS],
    permissions=[*manage.PERMISSIONS, *member.PERMISSIONS],
    events=EVENTS,
    contracts=[Store, Provider],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", [*manage.PERMISSIONS, *member.PERMISSIONS], label="Owner"),
        Role("manager", "manage", [*manage.PERMISSIONS, *member.PERMISSIONS], label="Manager"),
        Role("everyone", "member", member.PERMISSIONS, label="Everyone signed in"),
    ],
    personal_data=[PersonalData("ai.help", personal.export, personal.erase,
                                description="Agreements to AI help, and what was asked and written")],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.SEE: _("See the place's AI providers and usage"),
                       manage.SETUP: _("Switch AI on and choose its tasks, providers and limits"),
                       member.USE: _("Ask AI for help")},
)
