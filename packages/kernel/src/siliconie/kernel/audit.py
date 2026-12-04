"""Audit entries. The pipeline writes one for every command and every refusal; packages cannot turn it off.

An entry never holds secrets, passwords, card data, PINs or one-time codes: it names what changed, not the values.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID

from .ids import new_id

# Entries made before an actor's container is known (a refused sign-in, an unknown container) share this chain.
UNSCOPED_CHAIN = UUID("00000000-0000-7000-8000-000000000000")


@dataclass(frozen=True)
class AuditEntry:
    at: datetime
    operation: str
    outcome: Literal["ok", "refused", "failed"]
    request_id: UUID
    channel: str
    audience: str = ""  # the interface the request came through
    actor_id: UUID | None = None
    actor_kind: str = ""
    container_id: UUID | None = None
    chain: UUID = UNSCOPED_CHAIN  # the container's isolation boundary: one hash chain per boundary
    resource_type: str = ""
    resource_id: str = ""
    code: str = ""  # the error code of a refusal or failure
    decided_by: str = ""  # the authorizer that decided
    changed: tuple[str, ...] = ()  # names of changed fields, never their values
    id: UUID = field(default_factory=new_id)
