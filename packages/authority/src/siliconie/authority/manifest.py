"""Authority's manifest: roles and assignments, ownership as a relationship, and entitlements."""
from siliconie.kernel import Bool, Choice, Duration, Integration, Json, Many, Manifest, PersonalData, Role, Settings

from . import __version__
from .messages import FIELD_MESSAGES, MESSAGES
from .application import events, personal
from .application.catalogue import catalogue
from .application.listeners import LISTENERS
from .application.plugins import LastOwnerGuard, OfferedRoles, RoleAuthorizer, StoredEntitlements
from .application.ports import Store
from .domain.entities import IMPORTANT_CHANGES, ON_LEAVE
from .infrastructure.store import DjangoStore
from .interface import manage, member, platform

settings = Settings("authority", [
    Many("open", default=[], label="Permissions every member has here without a role, besides opening the place",
         choices=lambda: sorted(catalogue().permissions - catalogue().root_only)),
    Bool("roles.custom", default=True, label="This container may define its own roles"),
    Duration("assignment.max_duration", default=0, maximum="3650d",
             label="Longest time a manager may give a role for (0: no limit)"),
    Bool("entitlements.enforced", default=False, label="Only entitled features may be used here"),
    Bool("crossing.required", default=True,
         label="Platform staff must open access to a place, with a reason, before acting inside it"),
    Json("staff_changes.important", default=list(IMPORTANT_CHANGES),
         label="Changes staff make inside a place that the platform roles below are also told of, by the start "
               "of the operation's name (a place's owners hear of every change)"),
    Json("staff_changes.told", default=["super_admin"],
         label="Platform roles told when staff make an important change inside a place"),
    Choice("ownership.on_leave", default="container", choices=list(ON_LEAVE),
           label="What happens to a departing member's records: the container keeps them, they are orphaned, or "
                 "the person keeps them"),
])

MEMBER, MANAGE, PLATFORM = member.PERMISSIONS, manage.PERMISSIONS, platform.PERMISSIONS

LINKS = {"source": "https://github.com/siliconie/siliconie", "issues": "https://github.com/siliconie/siliconie/issues"}

manifest = Manifest(
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    name="authority",
    summary="Who may do what, where: roles, assignments, ownership and entitlements.",
    tier="core",
    categories=["foundation.access", "compliance.audit"],
    tags=["rbac", "rebac", "roles", "ownership", "entitlements"],
    links=LINKS,
    version=__version__,
    requires={"kernel": ">=0.3.7,<0.4", "identity": ">=0.1,<0.2", "container": ">=0.1.1,<0.2"},
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS],
    events=events.ALL,
    listeners=LISTENERS,
    permissions=[*MEMBER, *MANAGE, *PLATFORM],
    settings=settings,
    contracts=[Store],
    plugins=[DjangoStore, RoleAuthorizer, StoredEntitlements, LastOwnerGuard, OfferedRoles],
    integrations=[Integration("notifications", "siliconie.authority.infrastructure.notices", ">=0.1,<0.2")],
    personal_data=[
        PersonalData("authority.assignments", personal.export_assignments, personal.erase_assignments,
                     "The roles a person holds, and held, in each container."),
        PersonalData("authority.ownership", personal.export_ownership, personal.erase_ownership,
                     "The records a person owns or works on."),
    ],
    roles=[
        Role("member", "member", MEMBER, label="Member"),
        Role("manager", "manage", [*MEMBER, "authority.role.read", "authority.assignment.read",
                                   "authority.assignment.manage", "authority.ownership.manage"], label="Manager"),
        Role("owner", "manage", [*MEMBER, *MANAGE], label="Owner"),
        Role("super_admin", "platform", PLATFORM, label="Super administrator"),
        Role("place_admin", "platform", [platform.CROSS, platform.CROSSINGS], label="Place administrator",
             crosses=True),
        Role("support", "platform", ["authority.platform.read", "authority.access.explain", platform.CROSS,
                                     platform.CROSSINGS, "authority.role.read", "authority.assignment.read"],
             label="Support", crosses=True),
    ],
)
