"""The Siliconie Framework kernel.

Container-scoped models live in ``siliconie.kernel.data`` and test helpers in ``siliconie.kernel.testing``; both
are imported from there, after Django has started.
"""
from .audiences import Audience, Role
from .client import Page, allowed, can, page_of, paginate
from .context import Context, current
from .contracts import (ALLOW, DENY, Contract, Credentials, Decision, Download, Inbound, Incoming, Mode, Transfer,
                        Upload, contract, installed, plugin, push, registry)
from .delivery import Address, Template
from .errors import (ConfigurationError, Conflict, Forbidden, Invalid, KernelError, Limited, NotEntitled, NotFound,
                     Unauthenticated, field_text, in_language, message_text)
from .events import deliver, event, on
from .hierarchy import TypeSpec, types
from .ids import new_id
from .operations import Limit, command, query
from .packages import Integration, Manifest
from .personal import PersonalData
from .pipeline import Request, Response, authorize, execute, visible
from .relations import Relation
from .refs import ANONYMOUS, SYSTEM, ActorRef, ContainerRef, ResourceRef
from .settings import (CONTAINER, PLATFORM, Bool, Choice, Duration, Json, Many, Number, SecretRef, Settings, Text)

__version__ = "0.3.10"

__all__ = [
    "ALLOW", "ANONYMOUS", "Address", "Template", "CONTAINER", "DENY", "PLATFORM", "SYSTEM", "ActorRef", "Bool",
    "Choice", "ConfigurationError", "Conflict", "ContainerRef", "Context", "Contract", "Credentials", "Decision",
    "Duration", "Forbidden", "Download", "Inbound", "Incoming", "Transfer", "Upload", "Invalid", "Json", "KernelError",
    "push", "Limit", "Limited", "Integration", "Manifest", "Many", "Mode", "NotEntitled", "NotFound", "Number",
    "Audience", "Page", "PersonalData", "Relation", "Role", "Request", "ResourceRef", "Response", "SecretRef",
    "Settings", "Text", "Unauthenticated", "authorize", "command", "contract", "current", "deliver", "event", "execute",
    "installed", "new_id", "on", "plugin", "query", "registry", "visible", "allowed", "can", "paginate", "page_of",
    "message_text", "field_text", "in_language", "TypeSpec", "types",
]
