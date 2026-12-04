"""The kernel's own manifest: its contracts, built-in plug-ins, operations and events."""
from .builtins import DatabaseAuditSink, DjangoCache, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter
from .contracts import (AuditSink, Authentication, Cache, Authorizer, ContainerDirectory, Entitlements, EventBus,
                        IdempotencyStore, RateLimiter)
from .kernel_operations import (SecretChanged, SettingChanged, delete_secret, list_secrets, set_secret, set_setting,
                                show_settings, unset_setting)
from .jobs import DatabaseJobQueue, JobQueue
from .packages import Manifest
from .vault import DatabaseSecretStore, DatabaseSigningKeys, SecretStore, SigningKeys

manifest = Manifest(
    name="kernel",
    version="0.1.0",
    contracts=[Authentication, ContainerDirectory, Authorizer, Entitlements, AuditSink, EventBus, RateLimiter,
               IdempotencyStore, Cache, SecretStore, SigningKeys, JobQueue],
    plugins=[DatabaseAuditSink, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter, DjangoCache,
             DatabaseSecretStore, DatabaseSigningKeys, DatabaseJobQueue],
    commands=[set_setting, unset_setting, show_settings, set_secret, delete_secret, list_secrets],
    events=[SettingChanged, SecretChanged],
    permissions=["kernel.settings.change", "kernel.settings.read", "kernel.secrets.change", "kernel.secrets.read"],
)
