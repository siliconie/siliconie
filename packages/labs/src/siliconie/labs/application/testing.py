"""The place's catalogue of lab tests, and orders for them. A clinician seeing a patient orders tests; the lab
takes the sample, enters results (flagged against each test's range), and a second person checks and releases
them. Results never change once released. Every look is logged on the patient's record."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Released
from .ports import as_uuid, health, now, store


def set_test(ctx: Context, key: Any, given: dict[str, Any]) -> e.Test:
    place = ctx.container.id
    tid = as_uuid(key, "id")
    if tid is None:
        code = rules.code(given.get("code"))
        if store().tests.by_code(place, code) is not None:
            raise Refused("test_code_taken")
        t = e.Test(id=new_id(), container_id=place, code=code, name="")
    else:
        t = store().tests.get(tid)
        if t is None or t.container_id != place:
            raise Refused("no_such_test")
    if "name" in given or tid is None:
        t.name = rules.text(given.get("name", t.name), "name", 120, needed=True)
    if "sample" in given:
        t.sample = str(given["sample"] or "blood").strip().lower()
        if t.sample not in e.SAMPLES:
            raise Rejected("sample", "invalid_sample")
    if "kind" in given:
        t.kind = str(given["kind"] or e.NUMBER).strip().lower()
        if t.kind not in (e.NUMBER, e.TEXT):
            raise Rejected("kind", "invalid_test_kind")
    if "unit" in given:
        t.unit = rules.text(given["unit"], "unit", 20)
    for name in ("low", "high", "critical_low", "critical_high"):
        if name in given:
            setattr(t, name, rules.number(given[name], name))
    if "answers" in given:
        t.answers = rules.words(given["answers"], "answers")
    if "abnormal" in given:
        t.abnormal = rules.words(given["abnormal"], "abnormal")
    if "active" in given:
        t.active = bool(given["active"])
    rules.ranges(t)
    (store().tests.add if tid is None else store().tests.save)(t)
    ctx.changed("labs.test", resource=t.id)
    return t


def tests(ctx: Context, *, all_of_them: bool = False) -> list[e.Test]:
    return store().tests.of(ctx.container.id, active=None if all_of_them else True)


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Order:
    oid = as_uuid(key, "id")
    o = (store().orders.locked(oid) if lock else store().orders.get(oid)) if oid else None
    if o is None or o.container_id != ctx.container.id:
        raise Refused("no_such_lab_order")
    return o


def order(ctx: Context, visit: Any, codes: Any, *, urgent: bool = False, note: Any = "") -> e.Order:
    place = ctx.container.id
    vid = as_uuid(visit, "visit")
    v = health().visit(place, vid) if vid else None
    if v is None:
        raise Refused("no_such_visit")
    if v["status"] != "seeing" or v["clinician"] != ctx.actor.id:
        raise Refused("not_your_visit")
    wanted = [rules.code(c) for c in (codes or [])]
    if not wanted or len(wanted) > 30:
        raise Rejected("tests", "choose_tests")
    items = []
    for c in dict.fromkeys(wanted):
        t = store().tests.by_code(place, c)
        if t is None or not t.active:
            raise Rejected("tests", "unknown_test")
        items.append({"code": t.code, "name": t.name, "sample": t.sample, "kind": t.kind, "unit": t.unit,
                      "low": t.low, "high": t.high, "critical_low": t.critical_low, "critical_high": t.critical_high,
                      "answers": t.answers, "abnormal": t.abnormal, "value": None, "flag": "", "critical": False,
                      "comment": ""})
    at = now()
    o = e.Order(id=new_id(), container_id=place, number="", visit_id=v["id"], patient_id=v["patient"],
                ordered_by=ctx.actor.id, items=items, urgent=bool(urgent), note=rules.text(note, "note", 500),
                created_at=at)
    o.number = f"LAB-{at.year}-{store().orders.next_number(place, at.year):05d}"
    store().orders.add(o)
    health().looked(ctx, o.patient_id, "changed", f"lab order {o.number}")
    ctx.changed("labs.order", resource=o.id)
    return o


def worklist(ctx: Context) -> list[e.Order]:
    found = store().orders.of_place(ctx.container.id, [e.ORDERED, e.COLLECTED, e.RESULTED])
    return sorted(found, key=lambda o: (not o.urgent, o.created_at))


def collect(ctx: Context, key: Any, sample_number: Any) -> e.Order:
    o = get(ctx, key, lock=True)
    if o.status != e.ORDERED:
        raise Refused(f"lab_order_{o.status}")
    o.sample_number = rules.text(sample_number, "sample_number", 40, needed=True)
    o.status, o.collected_by, o.collected_at = e.COLLECTED, ctx.actor.id, now()
    store().orders.save(o)
    ctx.changed("labs.order", resource=o.id)
    return o


def enter(ctx: Context, key: Any, results: Any) -> e.Order:
    """Results by test code: {"FBC": "11.2"} or {"code": {"value", "comment"}}. Every test needs one."""
    o = get(ctx, key, lock=True)
    if o.status not in (e.COLLECTED, e.RESULTED):
        raise Refused("lab_order_not_collected" if o.status == e.ORDERED else f"lab_order_{o.status}")
    if not isinstance(results, dict):
        raise Rejected("results", "not_a_number")
    by_code = {str(k).strip().upper(): v for k, v in results.items()}
    for item in o.items:
        if item["code"] not in by_code:
            continue
        given = by_code.pop(item["code"])
        value, comment = (given.get("value"), given.get("comment")) if isinstance(given, dict) else (given, "")
        item["value"] = rules.result(item, value)
        item["flag"], item["critical"] = rules.flag(item, item["value"])
        item["comment"] = rules.text(comment, "results", 300)
    if by_code:
        raise Rejected("results", "not_on_the_order")
    if any(i["value"] is None for i in o.items):
        raise Rejected("results", "every_test_needs_a_result")
    o.status, o.resulted_by, o.resulted_at = e.RESULTED, ctx.actor.id, now()
    store().orders.save(o)
    health().looked(ctx, o.patient_id, "changed", f"results on {o.number}")
    ctx.changed("labs.order", resource=o.id)
    return o


def release(ctx: Context, key: Any) -> e.Order:
    o = get(ctx, key, lock=True)
    if o.status != e.RESULTED:
        raise Refused("lab_order_not_resulted" if o.status in (e.ORDERED, e.COLLECTED) else f"lab_order_{o.status}")
    if o.resulted_by == ctx.actor.id:
        raise Refused("check_someone_elses_results")
    o.status, o.released_by, o.released_at = e.RELEASED, ctx.actor.id, now()
    store().orders.save(o)
    health().looked(ctx, o.patient_id, "changed", f"released {o.number}")
    ctx.emit(Released(order=o.id, container=o.container_id, patient=o.patient_id, ordered_by=o.ordered_by,
                      critical=any(i["critical"] for i in o.items)))
    ctx.changed("labs.order", resource=o.id)
    return o


def cancel(ctx: Context, key: Any, reason: Any) -> e.Order:
    o = get(ctx, key, lock=True)
    if o.status in (e.RELEASED, e.CANCELLED):
        raise Refused(f"lab_order_{o.status}")
    o.reason = rules.text(reason, "reason", 500, needed=True)
    o.status = e.CANCELLED
    store().orders.save(o)
    ctx.changed("labs.order", resource=o.id)
    return o


def show(ctx: Context, key: Any) -> e.Order:
    o = get(ctx, key)
    health().looked(ctx, o.patient_id, "viewed", f"lab order {o.number}")
    return o


def of_patient(ctx: Context, patient: Any) -> list[e.Order]:
    pid = as_uuid(patient, "patient")
    if pid is None:
        raise Refused("no_such_patient")
    found = [o for o in store().orders.of_patient(pid) if o.container_id == ctx.container.id]
    health().looked(ctx, pid, "viewed", "lab results")
    return found


def mine(ctx: Context) -> list[e.Order]:
    out = []
    for pid in health().of_person(ctx.container.id, ctx.actor.id):
        out.extend(o for o in store().orders.of_patient(pid) if o.status == e.RELEASED)
    return out
