"""Reading input into typed dataclasses and writing results as JSON-safe data.

Input is strict: unknown fields are refused, required fields must be present, and values must have the declared
type. Every problem is collected, so the client sees all of them at once.
"""
from __future__ import annotations

import dataclasses
import enum
import hashlib
import json
import types
import typing
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, Mapping, Union, get_args, get_origin, get_type_hints
from uuid import UUID

from .errors import Invalid


class _Bad(Exception):
    def __init__(self, code: str) -> None:
        self.code = code


def load(cls: type, data: Any) -> Any:
    """Read ``data`` (a mapping from JSON) into the dataclass ``cls``. Raises ``Invalid`` listing every problem."""
    errors: dict[str, str] = {}
    value = _dataclass(cls, data, "", errors)
    if errors:
        raise Invalid(fields=errors)
    return value


def _dataclass(cls: type, data: Any, path: str, errors: dict[str, str]) -> Any:
    if not isinstance(data, Mapping):
        errors[path or "_"] = "object_expected"
        return None
    before = len(errors)
    hints = get_type_hints(cls)
    fields = {f.name: f for f in dataclasses.fields(cls) if f.init}
    for name in data:
        if name not in fields:
            errors[_join(path, str(name))] = "unknown_field"
    values: dict[str, Any] = {}
    for name, f in fields.items():
        where = _join(path, name)
        if name not in data:
            if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
                errors[where] = "required"
            continue
        try:
            values[name] = _value(hints[name], data[name], where, errors)
        except _Bad as bad:
            errors[where] = bad.code
    if len(errors) > before:
        return None
    return cls(**values)


def _value(tp: Any, value: Any, path: str, errors: dict[str, str]) -> Any:
    if tp is Any:
        return value
    origin = get_origin(tp)
    if origin in (Union, types.UnionType):
        arms = get_args(tp)
        if value is None:
            if type(None) in arms:
                return None
            raise _Bad("required")
        last = _Bad("invalid")
        for arm in arms:
            if arm is type(None):
                continue
            try:
                return _value(arm, value, path, errors)
            except _Bad as bad:
                last = bad
        raise last
    if value is None:
        raise _Bad("required")
    if origin is Literal:
        if value not in get_args(tp):
            raise _Bad("not_allowed")
        return value
    if origin in (list, tuple, set, frozenset) or tp in (list, tuple):
        if not isinstance(value, list):
            raise _Bad("list_expected")
        args = get_args(tp)
        item = args[0] if args else Any
        out = []
        for i, v in enumerate(value):
            try:
                out.append(_value(item, v, _join(path, str(i)), errors))
            except _Bad as bad:
                errors[_join(path, str(i))] = bad.code
        if origin is tuple or tp is tuple:
            return tuple(out)
        if origin in (set, frozenset):
            return origin(out)
        return out
    if origin is dict or tp is dict:
        if not isinstance(value, Mapping):
            raise _Bad("object_expected")
        args = get_args(tp)
        item = args[1] if len(args) == 2 else Any
        out_map = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise _Bad("invalid_key")
            try:
                out_map[k] = _value(item, v, _join(path, k), errors)
            except _Bad as bad:
                errors[_join(path, k)] = bad.code
        return out_map
    if dataclasses.is_dataclass(tp):
        return _dataclass(tp, value, path, errors)
    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        try:
            return tp(value)
        except ValueError:
            raise _Bad("not_allowed") from None
    if tp is bool:
        if not isinstance(value, bool):
            raise _Bad("boolean_expected")
        return value
    if tp is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise _Bad("integer_expected")
        return value
    if tp is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _Bad("number_expected")
        return float(value)
    if tp is str:
        if not isinstance(value, str):
            raise _Bad("text_expected")
        return value
    if tp is UUID:
        if isinstance(value, UUID):
            return value
        try:
            return UUID(str(value))
        except ValueError:
            raise _Bad("uuid_expected") from None
    if tp is Decimal:
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            raise _Bad("decimal_expected")
        try:
            return Decimal(value)
        except InvalidOperation:
            raise _Bad("decimal_expected") from None
    if tp is datetime:
        if isinstance(value, datetime):
            parsed = value
        else:
            try:
                parsed = datetime.fromisoformat(str(value))
            except ValueError:
                raise _Bad("datetime_expected") from None
        if parsed.tzinfo is None:
            raise _Bad("timezone_required")
        return parsed
    if tp is date:
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            raise _Bad("date_expected") from None
    raise TypeError(f"the kernel cannot read the type {tp!r}")


def _join(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name


def dump(value: Any) -> Any:
    """Turn a result into JSON-safe data: dataclasses become objects, UUIDs and decimals become text, times
    become ISO 8601."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: dump(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(k): dump(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [dump(v) for v in value]
    if isinstance(value, (UUID, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, enum.Enum):
        return dump(value.value)
    raise TypeError(f"the kernel cannot write a {type(value).__name__}")


def canonical(value: Any) -> str:
    """A stable JSON text of ``value``, for hashing."""
    return json.dumps(dump(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(*parts: Any) -> str:
    """A keyed hash of ``parts``. Keyed with Django's SECRET_KEY, so a stored fingerprint of input that held a
    secret cannot be guessed back."""
    import hmac

    from django.conf import settings

    return hmac.new(settings.SECRET_KEY.encode(), canonical(list(parts)).encode(), hashlib.sha256).hexdigest()


def input_type(fn: Any) -> type | None:
    """The input dataclass of a handler: the annotation of its second parameter, if it has one."""
    import inspect

    params = list(inspect.signature(fn).parameters.values())
    if len(params) < 2:
        return None
    hints = typing.get_type_hints(fn)
    tp = hints.get(params[1].name)
    if tp is None or not dataclasses.is_dataclass(tp):
        raise TypeError(f"{fn.__qualname__}: the input parameter must be annotated with a dataclass")
    return tp


def json_schema(tp: Any) -> dict[str, Any]:
    """The JSON Schema (draft 2020-12) of a type ``load`` reads or ``dump`` writes. Unknown fields are refused,
    as ``load`` refuses them."""
    if tp is Any or tp is None:
        return {}
    if tp is type(None):
        return {"type": "null"}
    origin = get_origin(tp)
    if origin in (Union, types.UnionType):
        arms = [json_schema(a) for a in get_args(tp)]
        return {"anyOf": arms}
    if origin is Literal:
        return {"enum": list(get_args(tp))}
    if origin in (list, tuple, set, frozenset) or tp in (list, tuple, set, frozenset):
        args = get_args(tp)
        out: dict[str, Any] = {"type": "array", "items": json_schema(args[0] if args else Any)}
        if origin in (set, frozenset):
            out["uniqueItems"] = True
        return out
    if origin is dict or tp is dict:
        args = get_args(tp)
        return {"type": "object", "additionalProperties": json_schema(args[1] if len(args) == 2 else Any)}
    if dataclasses.is_dataclass(tp):
        hints = get_type_hints(tp)
        props: dict[str, Any] = {}
        required = []
        for f in dataclasses.fields(tp):
            if not f.init:
                continue
            prop = json_schema(hints[f.name])
            if f.default is not dataclasses.MISSING:
                prop["default"] = dump(f.default)
            elif f.default_factory is dataclasses.MISSING:
                required.append(f.name)
            props[f.name] = prop
        out = {"type": "object", "properties": props, "additionalProperties": False}
        if required:
            out["required"] = required
        if tp.__doc__ and not tp.__doc__.startswith(tp.__name__ + "("):
            out["description"] = tp.__doc__.strip()
        return out
    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        return {"enum": [dump(m.value) for m in tp]}
    simple = {bool: {"type": "boolean"}, int: {"type": "integer"}, float: {"type": "number"},
              str: {"type": "string"}, UUID: {"type": "string", "format": "uuid"},
              Decimal: {"type": "string", "pattern": r"^-?\d+(\.\d+)?$"},
              datetime: {"type": "string", "format": "date-time"}, date: {"type": "string", "format": "date"}}
    if tp in simple:
        return dict(simple[tp])
    raise TypeError(f"the kernel cannot describe the type {tp!r}")


def output_type(fn: Any) -> Any:
    """The declared result type of a handler, or ``Any`` when it does not say."""
    return typing.get_type_hints(fn).get("return", Any)
