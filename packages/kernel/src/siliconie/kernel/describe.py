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
        "anonymous": op.anonymous, "input": input_schema, "output": json_schema(output_type(op.handler)),
        "limits": [{"count": lim.count, "seconds": lim.seconds, "per": lim.per} for lim in op.limits],
    }
    if op.resource:
        out["resource"] = op.resource
    if doc:
        out["description"] = doc
    return out


def describe(packages: list[str] | None = None) -> dict[str, Any]:
    from . import __version__

    ops = [op for op in operations.all() if not op.internal and (not packages or op.package in packages)]
    return {"siliconie": __version__, "error": {"$ref": ERROR},
            "operations": [describe_operation(op) for op in ops]}
