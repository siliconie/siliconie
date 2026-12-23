"""Container's manifest: the root wiring that brings its four layers together."""
from siliconie.kernel import (CONTAINER, PLATFORM, Bool, Duration, Json, Manifest, Many, Number, PersonalData, Role,
                              Settings, Template, TypeSpec, Integration)

from . import __version__
from .messages import FIELD_MESSAGES, MESSAGES
from .application.directory import StoredDirectory
from .application.events import ALL as EVENTS
from .application.kinds import PLUGINS as KINDS, ContainerKind
from .application.members import LISTENERS
from .application.personal import erase_person, export_person
from .application.ports import MemberGuard, RoleGuard, Store, TemplateRequirement, store
from .infrastructure.store import DjangoStore
from .interface import manage, member, platform


def _kind_codes() -> list[str]:
    return sorted(store().kinds.all())


settings = Settings("container", [
    Bool("workspaces.open", default=True, scope=PLATFORM, label="People may make workspaces of their own"),
    Number("depth.max", default=0, minimum=0, maximum=64,
           label="How many levels deep places may go, counting the place that sets it as 1 (0: no limit)"),
    Number("children.max", default=0, minimum=0, maximum=100000,
           label="Containers allowed directly inside (0: no limit)"),
    Many("children.kinds", default=[], choices=_kind_codes, label="Kinds allowed inside (none listed: any)"),
    Bool("invitations.open", default=True, label="Administrators may invite people"),
    Duration("invitation.lifetime", default="7d", minimum="1h", maximum="90d", label="How long invitations last"),
    Json("member.roles", default=["member"], label="Roles new members get"),
    Bool("join_on_sign_up", default=False, scope=CONTAINER, label="People who sign up here become members"),
])

LINKS = {"source": "https://github.com/siliconie/siliconie", "issues": "https://github.com/siliconie/siliconie/issues"}

manifest = Manifest(
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    name="container",
    summary="The tree of places people work in, who belongs to each, and how they join.",
    tier="core",
    categories=["foundation.structure"],
    tags=["workspaces", "organisations", "membership", "invitations", "templates"],
    links=LINKS,
    version=__version__,
    requires={"kernel": ">=0.3.6,<0.4", "identity": ">=0.1,<0.2"},
    contracts=[Store, TemplateRequirement, MemberGuard, RoleGuard, ContainerKind],
    plugins=[DjangoStore, StoredDirectory, *KINDS],
    integrations=[Integration("notifications", "siliconie.container.infrastructure.notices", ">=0.1,<0.2")],
    types=[
        TypeSpec("container", abstract=True, hooks="container.kind", summary="A place people belong to and work in"),
        TypeSpec("container.platform", extends="container", parent_version=1, summary="The root of a platform"),
        TypeSpec("container.organisation", extends="container", parent_version=1,
                 summary="A workspace: a business, a school, a group"),
        TypeSpec("container.build", summary="A request to build a place from a template"),
    ],
    commands=[*member.OPERATIONS, *manage.OPERATIONS, *platform.OPERATIONS],
    events=EVENTS,
    listeners=LISTENERS,
    permissions=[*member.PERMISSIONS, *manage.PERMISSIONS, *platform.PERMISSIONS],
    settings=settings,
    roles=[
        Role("everyone", "member", [member.DISCOVER, member.JOIN], label="Everyone signed in"),
        Role("member", "member", member.PERMISSIONS, label="Member"),
        # An invitation may name only one of these, so each can open the place by itself.
        Role("owner", "manage", [member.READ, *manage.PERMISSIONS], label="Owner"),
        Role("manager", "manage", [member.READ, manage.MEMBERS_READ, manage.MEMBERS, manage.INVITATIONS,
                                   manage.REQUESTS], label="Manager"),
        Role("super_admin", "platform", platform.PERMISSIONS, label="Super administrator"),
        Role("support", "platform", [platform.READ], label="Support"),
    ],
    personal_data=[PersonalData("container.memberships", export_person, erase_person,
                                "Memberships and requests to join")],
    templates=[
        Template("container.invitation", subject="You are invited to {{ name }}",
                 body="You are invited to join {{ name }}. Sign in and use this invitation code: {{ code }}. It "
                      "lasts {{ days }} days.",
                 translations={"sw": ("Umealikwa kujiunga na {{ name }}",
                                      "Umealikwa kujiunga na {{ name }}. Ingia na utumie nambari hii ya mwaliko: "
                                      "{{ code }}. Itadumu siku {{ days }}.")}),
    ],
)
