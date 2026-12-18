"""Experiments: two or more versions of something, each person always seeing the same one."""
from __future__ import annotations

import hashlib
import re
from datetime import timedelta
from typing import Any

from siliconie.kernel import Context, Invalid, new_id

from ..domain import entities as e
from ..domain.errors import Refused
from .ports import now, store

CODE_RE = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")
VARIANT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,19}$")


def _variants(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not 2 <= len(raw) <= 6:
        raise Invalid(fields={"variants": "invalid_variants"})
    out, seen = [], set()
    for v in raw:
        code = (v or {}).get("code") if isinstance(v, dict) else None
        weight = (v or {}).get("weight", 1) if isinstance(v, dict) else None
        if not isinstance(code, str) or not VARIANT_RE.fullmatch(code) or code in seen:
            raise Invalid(fields={"variants": "invalid_variants"})
        if not isinstance(weight, int) or isinstance(weight, bool) or not 1 <= weight <= 100:
            raise Invalid(fields={"variants": "invalid_variants"})
        seen.add(code)
        out.append({"code": code, "weight": weight})
    return out


def start(ctx: Context, code: str, name: str, variants: Any) -> e.Experiment:
    if not CODE_RE.fullmatch(code or ""):
        raise Invalid(fields={"code": "invalid_experiment_code"})
    s = store()
    if s.experiments.get(code) is not None:
        raise Refused("experiment_code_taken")
    item = e.Experiment(id=new_id(), code=code, name=(name or code)[:120], variants=_variants(variants),
                        created_at=now())
    s.experiments.add(item)
    ctx.changed("code", "variants", resource=item.id)
    return item


def end(ctx: Context, code: str) -> e.Experiment:
    s = store()
    item = s.experiments.get(code)
    if item is None:
        raise Refused("no_such_experiment")
    item.active = False
    s.experiments.save(item)
    ctx.changed("active", resource=item.id)
    return item


def variant(code: str, who: str) -> str | None:
    """Which version someone sees: the same for the same person every time, by the variants' weights."""
    item = store().experiments.get(code)
    if item is None or not item.active or not who:
        return None
    total = sum(v["weight"] for v in item.variants)
    point = int(hashlib.sha256(f"{code}:{who}".encode()).hexdigest()[:8], 16) % total
    for v in item.variants:
        if point < v["weight"]:
            return v["code"]
        point -= v["weight"]
    return item.variants[-1]["code"]


def results(code: str, days: int = 30) -> dict[str, Any]:
    item = store().experiments.get(code)
    if item is None:
        raise Refused("no_such_experiment")
    rows = store().events.exposures(code, now() - timedelta(days=days))
    return {"code": item.code, "name": item.name, "active": item.active, "variants": item.variants,
            "results": [{**r, "rate": round(r["converted"] / r["exposed"], 4) if r["exposed"] else None}
                        for r in rows]}
