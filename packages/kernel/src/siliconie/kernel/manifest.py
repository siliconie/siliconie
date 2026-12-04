"""The kernel's own manifest: its contracts, built-in plug-ins, operations and events."""
from .builtins import DatabaseAuditSink, DjangoCache, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter
from .contracts import (AuditSink, Authentication, Cache, Authorizer, ContainerDirectory, Entitlements, EventBus,
                        IdempotencyStore, RateLimiter)
from .kernel_operations import (SecretChanged, SettingChanged, delete_secret, dispatch, list_secrets, set_secret, set_setting,
                                show_settings, unset_setting)
from .delivery import Console, DeliveryChannel, DjangoEmail
from .jobs import DatabaseJobQueue, JobQueue
from .packages import Manifest
from .vault import DatabaseSecretStore, DatabaseSigningKeys, SecretStore, SigningKeys

manifest = Manifest(
    name="kernel",
    version="0.1.0",
    contracts=[Authentication, ContainerDirectory, Authorizer, Entitlements, AuditSink, EventBus, RateLimiter,
               IdempotencyStore, Cache, SecretStore, SigningKeys, JobQueue, DeliveryChannel],
    plugins=[DatabaseAuditSink, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter, DjangoCache,
             DatabaseSecretStore, DatabaseSigningKeys, DatabaseJobQueue, DjangoEmail,
             Console],
    commands=[set_setting, unset_setting, show_settings, set_secret, delete_secret, list_secrets,
              dispatch],
    events=[SettingChanged, SecretChanged],
    permissions=["kernel.settings.change", "kernel.settings.read", "kernel.secrets.change", "kernel.secrets.read",
                 "kernel.delivery.dispatch"],
)
