"""A machine-readable description of every operation a client can call, for generated clients and docs.

    python manage.py siliconie_schema > operations.json

Internal operations are left out: no client calls them.
"""
from __future__ import annotations

from typing import Any

from .operations import Operation, operations
from .schema import json_schema, output_type

ERROR = "https://siliconie.com/spec/kernel/error.schema.json"


def describe_operation(op: Operation) -> dict[str, Any]:
    input_schema = json_schema(op.input) if op.input is not None else {
        "type": "object", "properties": {}, "additionalProperties": False}
    doc = (op.handler.__doc__ or "").strip()
    out: dict[str, Any] = {
        "name": op.name, "kind": op.kind, "package": op.package, "permission": op.permission,
        "anonymous": op.anonymous, "audiences": list(op.audiences), "input": input_schema, "output": json_schema(output_type(op.handler)),
        "limits": [{"count": lim.count, "seconds": lim.seconds, "per": lim.per} for lim in op.limits],
    }
    if op.resource:
        out["resource"] = op.resource
    if doc:
        out["description"] = doc
    return out


def describe(packages: list[str] | None = None, audience: str | None = None) -> dict[str, Any]:
    """Every operation clients can call, optionally only one audience's interface, with the audiences and the
    roles packages suggest for them."""
    from . import __version__
    from .audiences import audiences, offered
    from .packages import about, installed
    from .relations import relations

    ops = [op for op in operations.all() if not op.internal and (not packages or op.package in packages)
           and (audience is None or offered(op, audience))]
    return {
        "siliconie": __version__, "error": {"$ref": ERROR},
        "audiences": [{"name": a.name, "label": a.label, "scope": a.scope, "description": a.description}
                      for a in audiences.all() if audience is None or a.name == audience],
        "roles": [{"name": r.name, "audience": r.audience, "label": r.label, "permissions": sorted(r.permissions)}
                  for r in audiences.roles(audience)],
        "relations": [{"resource": res, "name": name, "permissions": sorted(perms)}
                      for res in relations.resources() if not packages or res.split(".")[0] in packages
                      for name, perms in relations.of(res).items()],
        "packages": [about(m) for name, m in sorted(installed.items()) if not packages or name in packages],
        "operations": [describe_operation(op) for op in ops],
    }
