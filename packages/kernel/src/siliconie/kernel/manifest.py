"""The kernel's own manifest: its contracts, built-in plug-ins, operations and events."""
from . import __version__
from .builtins import DatabaseAuditSink, DjangoCache, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter
from .contracts import (AuditSink, Authentication, Cache, Authorizer, ContainerDirectory, Entitlements, EventBus,
                        IdempotencyStore, RateLimiter)
from .kernel_operations import (SecretChanged, SettingChanged, delete_secret, describe_operations, dispatch,
                                list_secrets, set_secret,
                                set_setting, show_capabilities, show_settings, unset_setting)
from .delivery import Console, DeliveryChannel, DjangoEmail
from .jobs import DatabaseJobQueue, JobQueue
from .packages import Manifest, installed
from .settings import Json, Many, Settings
from .vault import DatabaseSecretStore, DatabaseSigningKeys, SecretStore, SigningKeys

settings = Settings("kernel", [
    Many("packages.disabled", default=[], label="Packages turned off here",
         choices=lambda: [name for name in installed if name != "kernel"]),
    Json("rate_limits", default={}, label="Tighter rate limits, by operation"),
])

manifest = Manifest(
    name="kernel",
    version=__version__,
    contracts=[Authentication, ContainerDirectory, Authorizer, Entitlements, AuditSink, EventBus, RateLimiter,
               IdempotencyStore, Cache, SecretStore, SigningKeys, JobQueue, DeliveryChannel],
    plugins=[DatabaseAuditSink, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter, DjangoCache,
             DatabaseSecretStore, DatabaseSigningKeys, DatabaseJobQueue, DjangoEmail,
             Console],
    commands=[set_setting, unset_setting, show_settings, set_secret, delete_secret, list_secrets,
              dispatch, show_capabilities, describe_operations],
    events=[SettingChanged, SecretChanged],
    settings=settings,
    permissions=["kernel.settings.change", "kernel.settings.read", "kernel.secrets.change", "kernel.secrets.read",
                 "kernel.delivery.dispatch", "kernel.capabilities.read"],
)
