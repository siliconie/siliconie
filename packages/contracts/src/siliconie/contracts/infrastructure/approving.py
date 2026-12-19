"""Plugs contracts, changes and certificates into approvals."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, plugin

from ..application.agreements import ContractApproval
from ..application.certificates import CertificateApproval
from ..application.changes import ChangeApproval
from ..application.ports import refusals


@plugin("contracts_contract", default=True)
class Contracts(ContractApproval):
    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        with refusals():
            super().approved(ctx, subject_id, request)


@plugin("contracts_change", default=True)
class Changes(ChangeApproval):
    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        with refusals():
            super().approved(ctx, subject_id, request)


@plugin("contracts_certificate", default=True)
class Certificates(CertificateApproval):
    def approved(self, ctx: Context, subject_id: str, request: Any) -> None:
        with refusals():
            super().approved(ctx, subject_id, request)
