"""Schedules' manifest: the root wiring that brings its four layers together."""
from django.utils.translation import gettext_lazy as _

from siliconie.kernel import Manifest, Role

from . import __version__
from .application.ports import Store
from .infrastructure.store import DjangoStore
from .interface import manage, public
from .messages import FIELD_MESSAGES, MESSAGES

manifest = Manifest(
    name="schedules",
    summary="Timetables with capacity: recurring departures, what each can still carry, and holds on it.",
    tier="supporting",
    categories=["work.scheduling", "sectors.transport"],
    tags=["timetables", "departures", "capacity"],
    links={"source": "https://github.com/siliconie/siliconie",
           "issues": "https://github.com/siliconie/siliconie/issues"},
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "geo": ">=0.1.0,<0.2"},
    commands=[*manage.OPERATIONS, *public.OPERATIONS],
    permissions=[*manage.PERMISSIONS, public.LOOK],
    contracts=[Store],
    plugins=[DjangoStore],
    roles=[
        Role("owner", "manage", manage.PERMISSIONS, label="Owner"),
        Role("manager", "manage", manage.PERMISSIONS, label="Manager"),
    ],
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    permission_labels={manage.KEEP: _("Set the place's timetables and departures"),
                       manage.READ: _("See the place's timetables and departures"),
                       public.LOOK: _("Find public departures")},
)
