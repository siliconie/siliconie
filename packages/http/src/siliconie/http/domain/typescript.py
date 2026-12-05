"""Turn the kernel's JSON Schemas into TypeScript types, as readable text.

Only the parts of JSON Schema the kernel writes are understood (``siliconie.kernel.schema.json_schema``):
``type``, ``properties``, ``required``, ``additionalProperties``, ``items``, ``enum``, ``anyOf`` and
``description``. Anything else becomes ``unknown``, which is safe: the client must then check the value.
"""
from __future__ import annotations

import json
import re
from typing import Any

IDENTIFIER = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")
INDENT = "  "


def type_name(operation: str, suffix: str) -> str:
    """``identity.person.list`` + ``Input`` -> ``IdentityPersonListInput``."""
    words = re.split(r"[._]", operation)
    return "".join(w[:1].upper() + w[1:] for w in words if w) + suffix


def key(name: str) -> str:
    return name if IDENTIFIER.match(name) else json.dumps(name)


def comment(text: str, depth: int) -> list[str]:
    pad = INDENT * depth
    lines = [line.rstrip() for line in text.strip().splitlines()]
    if len(lines) == 1:
        return [f"{pad}/** {lines[0]} */"]
    return [f"{pad}/**", *[f"{pad} * {line}".rstrip() for line in lines], f"{pad} */"]


def to_typescript(schema: dict[str, Any], depth: int = 0, *, output: bool = False) -> str:
    """The TypeScript type for ``schema``. In an ``output`` every property is present, since the kernel
    writes every field; in an input a property with a default may be left out."""
    if not schema:
        return "unknown"
    if "anyOf" in schema:
        arms = [to_typescript(arm, depth, output=output) for arm in schema["anyOf"]]
        return " | ".join(dict.fromkeys(_wrap(a) for a in arms))
    if "enum" in schema:
        return " | ".join(json.dumps(v) for v in schema["enum"]) or "never"
    kind = schema.get("type")
    if kind == "null":
        return "null"
    if kind == "boolean":
        return "boolean"
    if kind in ("integer", "number"):
        return "number"
    if kind == "string":
        return "string"
    if kind == "array":
        return f"Array<{to_typescript(schema.get('items', {}), depth, output=output)}>"
    if kind == "object":
        return _object(schema, depth, output)
    return "unknown"


def _wrap(text: str) -> str:
    return f"({text})" if "=>" in text else text


def _object(schema: dict[str, Any], depth: int, output: bool) -> str:
    props: dict[str, Any] = schema.get("properties") or {}
    extra = schema.get("additionalProperties", True)
    if not props:
        if extra is False:
            return "Record<string, never>"
        value = to_typescript(extra, depth, output=output) if isinstance(extra, dict) else "unknown"
        return f"Record<string, {value}>"
    required = set(schema.get("required") or [])
    pad = INDENT * (depth + 1)
    lines = ["{"]
    for name, prop in props.items():
        if prop.get("description"):
            lines.extend(comment(prop["description"], depth + 1))
        optional = "" if output or name in required else "?"
        lines.append(f"{pad}{key(name)}{optional}: {to_typescript(prop, depth + 1, output=output)};")
    lines.append(INDENT * depth + "}")
    return "\n".join(lines)
