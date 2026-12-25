"""Checks on what people give, free of storage."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

_ICD10 = re.compile(r"^[A-TV-Z][0-9][0-9AB](\.[0-9A-TV-Z]{1,4})?$")


def text(value: Any, name: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > most:
        raise Rejected(name, "too_long")
    return out


def choice(value: Any, name: str, allowed: tuple[str, ...], code: str, default: str = "") -> str:
    out = str(value or default).strip().lower()
    if out not in allowed:
        raise Rejected(name, code)
    return out


def vitals(given: Any) -> dict[str, float]:
    if not isinstance(given, dict) or not given:
        raise Rejected("vitals", "invalid_vitals")
    out: dict[str, float] = {}
    for k, v in given.items():
        if k not in e.VITALS or v in (None, ""):
            raise Rejected("vitals", "invalid_vitals")
        try:
            n = float(Decimal(str(v)))
        except (InvalidOperation, ValueError):
            raise Rejected("vitals", "invalid_vitals") from None
        low, high, _ = e.VITALS[k]
        if not low <= n <= high:
            raise Rejected("vitals", "vital_out_of_range")
        out[k] = round(n, 1)
    if "systolic" in out and "diastolic" in out and out["diastolic"] >= out["systolic"]:
        raise Rejected("vitals", "vital_out_of_range")
    return out


def flags(v: dict[str, float]) -> list[str]:
    out = []
    for k, n in v.items():
        normal = e.VITALS[k][2]
        if normal is None:
            continue
        if n < normal[0]:
            out.append(f"{k} low")
        elif n > normal[1]:
            out.append(f"{k} high")
    return out


def bmi(v: dict[str, float]) -> float | None:
    if v.get("weight") and v.get("height"):
        return round(v["weight"] / (v["height"] / 100) ** 2, 1)
    return None


def diagnoses(given: Any) -> list[dict]:
    out = []
    for d in given or []:
        if not isinstance(d, dict):
            raise Rejected("diagnoses", "invalid_diagnosis")
        code = str(d.get("code") or "").strip().upper()
        if code and not _ICD10.match(code):
            raise Rejected("diagnoses", "invalid_icd10")
        out.append({"code": code, "name": text(d.get("name"), "diagnoses", 200, needed=True),
                    "primary": bool(d.get("primary"))})
    if len(out) > 20:
        raise Rejected("diagnoses", "too_many")
    if sum(1 for d in out if d["primary"]) > 1:
        raise Rejected("diagnoses", "one_primary_diagnosis")
    if out and not any(d["primary"] for d in out):
        out[0]["primary"] = True
    return out


def queue_key(v: e.Visit) -> tuple:
    return (e.PRIORITIES.index(v.priority), v.arrived_at)
