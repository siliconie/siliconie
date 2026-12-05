"""The kind taxonomy, which platform staff manage. Packages may ship kinds of their own, which staff cannot
archive."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, NotFound, new_id
from siliconie.kernel.settings import declared

from ..domain import rules
from ..domain.entities import ACTIVE, ARCHIVED, Kind
from ..domain.errors import Blocked, Rejected
from .ports import now, refusals, store


def clean_settings(values: Any, field: str) -> dict[str, Any]:
    """Settings a kind or template gives to new containers: declared keys, valid values."""
    if not isinstance(values, dict):
        raise Rejected(field, "object_expected")
    out = {}
    for key, value in values.items():
        setting = declared.get(key)
        if setting is None or setting.scope != "container":
            raise Rejected(field, "unknown_setting")
        try:
            out[key] = setting.clean(value)
        except ValueError:
            raise Rejected(field, "invalid_value") from None
    return out


def _check(kind: Kind, kinds: dict[str, Kind]) -> None:
    rules.check_code(kind.code)
    kind.name = rules.check_name(kind.name)
    rules.check_kind_parent(kind.code, kind.parent, kinds)
    unknown = [p for p in kind.parents if p not in kinds and p != kind.code]
    if unknown:
        raise Rejected("parents", "unknown_kind")
    kind.defaults = clean_settings(kind.defaults, "defaults")


def get(code: str) -> Kind:
    found = store().kinds.get(code)
    if found is None:
        raise NotFound(code="kind_not_found")
    return found


def define(ctx: Context | None, *, code: str, name: str, parent: str | None = None, abstract: bool = False,
           can_be_root: bool = False, parents: list[str] | None = None, isolates: bool = False,
           defaults: dict[str, Any] | None = None, package: str = "") -> Kind:
    s = store()
    kinds = s.kinds.all()
    with refusals():
        if code in kinds:
            raise Rejected("code", "taken")
        kind = Kind(id=new_id(), code=code, name=name, parent=parent, abstract=abstract, can_be_root=can_be_root,
                    parents=list(dict.fromkeys(parents or [])), isolates=isolates, defaults=defaults or {},
                    package=package, created_at=now())
        _check(kind, kinds)
    s.kinds.add(kind)
    if ctx is not None:
        ctx.changed("kind", resource=kind.id)
    return kind


def ensure(code: str, name: str, **options: Any) -> Kind:
    """The kind, defined the first time it is asked for. For packages and installs."""
    found = store().kinds.get(code)
    return found if found is not None else define(None, code=code, name=name, **options)


CHANGEABLE = ("name", "parent", "abstract", "can_be_root", "parents", "isolates", "defaults")


def update(ctx: Context, code: str, changes: dict[str, Any]) -> Kind:
    kind = get(code)
    changes = {k: v for k, v in changes.items() if k in CHANGEABLE and v is not None}
    for k, v in changes.items():
        setattr(kind, k, v)
    with refusals():
        _check(kind, store().kinds.all())
    store().kinds.save(kind)
    ctx.changed(*changes, resource=kind.id)
    return kind


def set_status(ctx: Context, code: str, archived: bool) -> Kind:
    kind = get(code)
    with refusals():
        if archived and kind.package:
            raise Blocked("kind_shipped", "This kind comes with a package and cannot be archived.")
        if not archived and kind.parent:
            above = store().kinds.get(kind.parent)
            if above is not None and not above.active:
                raise Blocked("parent_kind_archived", "Restore the broader kind first.")
    kind.status = ARCHIVED if archived else ACTIVE
    store().kinds.save(kind)
    ctx.changed("status", resource=kind.id)
    return kind


def tree() -> list[dict[str, Any]]:
    """The taxonomy as nested nodes, broadest kinds first."""
    kinds = store().kinds.all()
    below: dict[str | None, list[Kind]] = {}
    for k in kinds.values():
        below.setdefault(k.parent if k.parent in kinds else None, []).append(k)

    def node(k: Kind) -> dict[str, Any]:
        above = rules.defaults(k.parent, kinds) if k.parent in kinds else {}
        return {"code": k.code, "name": k.name, "abstract": k.abstract, "status": k.status,
                "inherited": {key: v for key, v in above.items() if key not in k.defaults},
                "children": [node(c) for c in sorted(below.get(k.code, []), key=lambda c: c.code)]}

    return [node(k) for k in sorted(below.get(None, []), key=lambda k: k.code)]
