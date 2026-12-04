"""A setting kept per audience: a map from audience name to a value, such as
``{"platform": 2, "manage": 1, "member": 1}``. An audience missing from the map uses the ``member`` value."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from siliconie.kernel.settings import Setting, seconds


@dataclass(frozen=True, kw_only=True)
class ByAudience(Setting):
    kind: Literal["number", "duration"] = "number"
    minimum: int | None = None
    maximum: int | None = None

    def clean(self, value: Any) -> Any:
        if not isinstance(value, dict) or not value:
            raise ValueError("audience_map_expected")
        out = {}
        for audience, v in value.items():
            if not isinstance(audience, str):
                raise ValueError("audience_map_expected")
            n = seconds(v) if self.kind == "duration" else v
            if isinstance(n, bool) or not isinstance(n, int):
                raise ValueError("number_expected")
            if self.minimum is not None and n < self.minimum:
                raise ValueError("too_small")
            if self.maximum is not None and n > self.maximum:
                raise ValueError("too_large")
            out[audience] = n
        return out


@dataclass(frozen=True, kw_only=True)
class OidcProviders(Setting):
    """A list of OpenID Connect providers, each a map with ``name``, ``issuer``, ``client_id``, ``secret`` (a
    ``secret://`` reference), ``redirect_uris`` and, if wanted, ``label``, ``scopes``, ``auth`` and ``extra``."""

    def clean(self, value: Any) -> Any:
        from ..domain.errors import Rejected
        from ..domain.oidc import parse_providers

        try:
            parse_providers(value)
        except Rejected as exc:
            raise ValueError(exc.code) from None
        return value
