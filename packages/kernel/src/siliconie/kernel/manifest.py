"""The kernel's own manifest: its contracts, built-in plug-ins, operations and events."""
from . import __version__
from .messages import FIELD_MESSAGES, MESSAGES
from .audiences import MANAGE, MEMBER, PLATFORM, Role
from .builtins import DatabaseAuditSink, DjangoCache, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter
from .contracts import (AuditSink, Inbound, Push, Transfer, Authentication, Cache, Authorizer, ContainerDirectory,
                        Entitlements, EventBus, IdempotencyStore, RateLimiter)
from .kernel_operations import (ChangeTold, PersonalDataErased, SecretChanged, SettingChanged, delete_secret,
                                describe_operations,
                                dispatch, erase_personal_data, export_personal_data, list_secrets, set_secret,
                                list_packages, package_versions, set_setting, show_capabilities, show_settings,
                                unset_setting, my_settings, set_mine, unset_mine, their_settings)
from .records import cancel_job, list_audit, list_events, list_jobs, retry_job
from .delivery import Console, DeliveryChannel, DjangoEmail
from .jobs import DatabaseJobQueue, JobQueue
from .packages import Manifest, installed
from .settings import Duration, Json, Many, Settings, Text
from .vault import DatabaseSecretStore, DatabaseSigningKeys, SecretStore, SigningKeys

LINKS = {"source": "https://github.com/siliconie/siliconie", "issues": "https://github.com/siliconie/siliconie/issues"}

settings = Settings("kernel", [
    Many("packages.disabled", default=[], label="Packages turned off here",
         choices=lambda: [name for name in installed if name != "kernel"]),
    Json("rate_limits", default={}, label="Tighter rate limits, by operation"),
    Duration("deleted_retention", default="30d", maximum="3650d", label="How long deleted records can be restored"),
    # How emails sent from a place look (each place inherits its parent's, so a platform sets them once).
    Text("email.brand", default="", max_length=80, label="Name shown at the top of emails"),
    Text("email.color", default="#0F766E", max_length=7, label="Colour of emails' bar and buttons (#RRGGBB)"),
    Text("email.on_color", default="#FFFFFF", max_length=7, label="Colour of the words on emails' buttons"),
    Text("email.logo", default="", max_length=500, label="Logo shown at the top of emails (an https address)"),
    Text("email.footer", default="", max_length=300, label="Line at the foot of emails"),
])

manifest = Manifest(
    messages=MESSAGES,
    field_messages=FIELD_MESSAGES,
    name="kernel",
    version=__version__,
    contracts=[Authentication, ContainerDirectory, Authorizer, Entitlements, AuditSink, EventBus, RateLimiter,
               IdempotencyStore, Cache, SecretStore, SigningKeys, JobQueue, DeliveryChannel, Inbound, Transfer,
               Push],
    plugins=[DatabaseAuditSink, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter, DjangoCache,
             DatabaseSecretStore, DatabaseSigningKeys, DatabaseJobQueue, DjangoEmail,
             Console],
    commands=[set_setting, unset_setting, show_settings, my_settings, set_mine, unset_mine, their_settings,
              set_secret, delete_secret, list_secrets,
              dispatch, show_capabilities, describe_operations, list_packages, package_versions,
              export_personal_data, erase_personal_data, list_audit, list_events, list_jobs, cancel_job,
              retry_job],
    events=[SettingChanged, SecretChanged, PersonalDataErased, ChangeTold],
    settings=settings,
    audiences=[PLATFORM, MANAGE, MEMBER],
    roles=[
        Role("super_admin", "platform", ["kernel.settings.change", "kernel.settings.read", "kernel.secrets.change",
                                         "kernel.secrets.read", "kernel.personal_data.export",
                                         "kernel.personal_data.erase", "kernel.capabilities.read",
                                         "kernel.packages.read", "kernel.audit.read", "kernel.events.read",
                                         "kernel.jobs.read", "kernel.jobs.manage"],
             label="Super administrator"),
        Role("support", "platform", ["kernel.settings.read", "kernel.capabilities.read", "kernel.packages.read",
                                     "kernel.audit.read", "kernel.events.read", "kernel.jobs.read"],
             label="Support"),
        Role("owner", "manage", ["kernel.settings.change", "kernel.settings.read", "kernel.secrets.change",
                                 "kernel.secrets.read", "kernel.personal_data.export", "kernel.personal_data.erase",
                                 "kernel.capabilities.read", "kernel.audit.read", "kernel.settings.mine"],
             label="Owner"),
        Role("manager", "manage", ["kernel.settings.read", "kernel.capabilities.read", "kernel.settings.mine"],
             label="Manager"),
        Role("member", "member", ["kernel.capabilities.read", "kernel.settings.mine"], label="Member"),
    ],
    permissions=["kernel.settings.change", "kernel.settings.read", "kernel.settings.mine", "kernel.secrets.change",
                 "kernel.secrets.read",
                 "kernel.delivery.dispatch", "kernel.capabilities.read",
                 "kernel.personal_data.export", "kernel.personal_data.erase", "kernel.packages.read",
                 "kernel.audit.read", "kernel.events.read", "kernel.jobs.read", "kernel.jobs.manage"],
    summary="The pipeline every operation runs through: contracts, settings, audit, events and jobs.",
    tier="kernel",
    categories=["foundation.runtime", "compliance.audit"],
    tags=["pipeline", "settings", "events", "jobs", "multi-tenant"],
    links=LINKS,
)
