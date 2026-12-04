"""The kernel's own manifest: its contracts, built-in plug-ins, operations and events."""
from .builtins import DatabaseAuditSink, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter
from .contracts import (AuditSink, Authentication, Authorizer, ContainerDirectory, Entitlements, EventBus,
                        IdempotencyStore, RateLimiter)
from .kernel_operations import SettingChanged, set_setting, show_settings, unset_setting
from .packages import Manifest

manifest = Manifest(
    name="kernel",
    version="0.1.0",
    contracts=[Authentication, ContainerDirectory, Authorizer, Entitlements, AuditSink, EventBus, RateLimiter,
               IdempotencyStore],
    plugins=[DatabaseAuditSink, DatabaseEventBus, DatabaseIdempotencyStore, MemoryRateLimiter],
    commands=[set_setting, unset_setting, show_settings],
    events=[SettingChanged],
    permissions=["kernel.settings.change", "kernel.settings.read"],
)
