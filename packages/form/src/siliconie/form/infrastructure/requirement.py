"""Form's plug-in for container's template requirements: a template's ``form.application`` requirement, with
options ``{"form": id}``, asks the builder to answer that form first."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import plugin

from siliconie.container.interface.api import TemplateRequirement

from ..application import applications


@plugin("form", default=True)
class ApplicationForm(TemplateRequirement):
    key = applications.KEY

    def check(self, ctx: Any, template: str, options: Any, parent: UUID | None) -> None:
        applications.check(ctx, options)

    def evidence(self, ctx: Any, template: str, options: Any, person: UUID) -> dict[str, Any] | None:
        return applications.evidence(ctx, options, person)

    def show(self, ctx: Any, evidence: dict[str, Any]) -> list[dict[str, Any]]:
        return applications.show(ctx, evidence)

    def asks(self, ctx: Any, options: Any) -> dict[str, Any] | None:
        return applications.asks(ctx, options)
