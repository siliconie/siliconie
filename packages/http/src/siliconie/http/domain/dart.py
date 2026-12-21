"""Turn the kernel's JSON Schemas into Dart types and names, for the Dart SDK.

Dart has no structural types, so an input becomes a method's named parameters and anything shaped like an object
stays a ``Map<String, dynamic>``. Only the parts of JSON Schema the kernel writes are understood; anything else
becomes ``dynamic``, which is safe: the caller must then check the value.
"""
from __future__ import annotations

import json
import re
from typing import Any

RESERVED = frozenset("""abstract as assert async await base break case catch class const continue covariant default
deferred do dynamic else enum export extends extension external factory false final finally for Function get hide if
implements import in interface is late library mixin new null of on operator part required rethrow return sealed set
show static super switch sync this throw true try type typedef var void when while with yield""".split())


def camel(text: str, upper: bool = False) -> str:
    """``sale_create`` -> ``saleCreate``; with ``upper``, ``SaleCreate``."""
    words = [w for w in re.split(r"[^A-Za-z0-9]+", text) if w]
    if not words:
        return "_"
    name = "".join(w[:1].upper() + w[1:] for w in words)
    name = name if upper else name[:1].lower() + name[1:]
    if name[:1].isdigit():
        name = "n" + name
    return name + "_" if name in RESERVED else name


def literal(text: str) -> str:
    """A Dart string literal: single quotes, with ``$`` and quotes escaped."""
    return "'" + json.dumps(text)[1:-1].replace("'", "\\'").replace("$", "\\$") + "'"


def comment(text: str, pad: str) -> list[str]:
    return [f"{pad}/// {line.rstrip()}".rstrip() for line in text.strip().splitlines()]


def to_dart(schema: dict[str, Any]) -> str:
    """The Dart type for ``schema``, without the ``?`` a value that may be null takes (see ``nullable``)."""
    if not schema:
        return "dynamic"
    if "anyOf" in schema:
        arms = [arm for arm in schema["anyOf"] if arm.get("type") != "null"]
        kinds = {to_dart(arm) for arm in arms}
        return kinds.pop() if len(kinds) == 1 else "dynamic"
    if "enum" in schema:
        kinds = {type(v) for v in schema["enum"] if v is not None}
        return {str: "String", bool: "bool", int: "int"}.get(kinds.pop(), "dynamic") if len(kinds) == 1 else "dynamic"
    kind = schema.get("type")
    if kind == "boolean":
        return "bool"
    if kind == "integer":
        return "int"
    if kind == "number":
        return "num"
    if kind == "string":
        return "String"
    if kind == "array":
        return f"List<{to_dart(schema.get('items', {}))}>"
    if kind == "object":
        return "Map<String, dynamic>"
    return "dynamic"


def nullable(schema: dict[str, Any]) -> bool:
    return schema.get("type") == "null" or any(arm.get("type") == "null" for arm in schema.get("anyOf", []))
