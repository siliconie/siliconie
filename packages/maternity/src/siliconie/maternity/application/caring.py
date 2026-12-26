"""Pregnancies, antenatal contacts, deliveries with their newborns, losses, the due list and the figures."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Delivered
from .ports import as_uuid, health, now, store, zone


def _today(ctx: Context) -> date:
    return now().astimezone(zone(ctx)).date()


def _day(value: Any, name: str) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(name, "invalid") from None


def open_pregnancy(ctx: Context, given: dict[str, Any]) -> e.Pregnancy:
    place = ctx.container.id
    pid = as_uuid(given.get("patient"), "patient")
    p = health().patient(place, pid) if pid else None
    if p is None:
        raise Refused("no_such_patient")
    if p.get("sex") == "male":
        raise Refused("not_a_mother")
    if store().pregnancies.ongoing_of(place, pid) is not None:
        raise Refused("pregnancy_open_already")
    today = _today(ctx)
    lmp, edd = _day(given.get("lmp"), "lmp"), _day(given.get("edd"), "edd")
    if lmp is None and edd is None:
        raise Rejected("lmp", "give_lmp_or_edd")
    if lmp is not None and not today - timedelta(days=300) <= lmp <= today:
        raise Rejected("lmp", "not_a_likely_date")
    edd = edd or rules.edd(lmp)
    if not today - timedelta(days=60) <= edd <= today + timedelta(days=300):
        raise Rejected("edd", "not_a_likely_date")
    at = now()
    x = e.Pregnancy(id=new_id(), container_id=place, number="", patient_id=pid, lmp=lmp, edd=edd,
                    gravida=rules.number(given.get("gravida") or 1, "gravida", 1, 30),
                    para=rules.number(given.get("para") or 0, "para", 0, 30),
                    risks=[rules.text(r, "risks", 120, needed=True) for r in (given.get("risks") or [])][:20],
                    opened_by=ctx.actor.id, opened_at=at)
    if x.para >= x.gravida:
        raise Rejected("para", "para_beyond_gravida")
    x.number = f"ANC-{at.year}-{store().pregnancies.next_number(place, at.year):05d}"
    store().pregnancies.add(x)
    health().looked(ctx, pid, "changed", f"pregnancy {x.number}")
    ctx.changed("maternity.pregnancy", resource=x.id)
    return x


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Pregnancy:
    xid = as_uuid(key, "id")
    x = (store().pregnancies.locked if lock else store().pregnancies.get)(xid) if xid else None
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_pregnancy")
    return x


def _ongoing(x: e.Pregnancy) -> None:
    if x.status != e.ONGOING:
        raise Refused("pregnancy_over")


def set_risks(ctx: Context, key: Any, risks: Any) -> e.Pregnancy:
    x = get(ctx, key, lock=True)
    _ongoing(x)
    if not isinstance(risks, list):
        raise Rejected("risks", "invalid")
    x.risks = [rules.text(r, "risks", 120, needed=True) for r in risks][:20]
    store().pregnancies.save(x)
    health().looked(ctx, x.patient_id, "changed", f"pregnancy {x.number} risks")
    ctx.changed("maternity.pregnancy", resource=x.id)
    return x


def add_contact(ctx: Context, key: Any, given: dict[str, Any]) -> e.Contact:
    x = get(ctx, key)
    _ongoing(x)
    on = _today(ctx)
    c = e.Contact(id=new_id(), container_id=x.container_id, pregnancy_id=x.id, on=on,
                  weeks=rules.weeks(x.lmp, x.edd, on),
                  weight_kg=rules.number(given.get("weight_kg"), "weight_kg", 25, 250, whole=False),
                  systolic=rules.number(given.get("systolic"), "systolic", 50, 260),
                  diastolic=rules.number(given.get("diastolic"), "diastolic", 30, 180),
                  fundal_height_cm=rules.number(given.get("fundal_height_cm"), "fundal_height_cm", 5, 50),
                  fetal_heart_rate=rules.number(given.get("fetal_heart_rate"), "fetal_heart_rate", 50, 250),
                  presentation=rules.choice(given.get("presentation") or "unknown", "presentation",
                                            e.PRESENTATIONS, "invalid_presentation"),
                  notes=rules.text(given.get("notes"), "notes", 4000),
                  next_due=_day(given.get("next_due"), "next_due") or rules.next_contact(x.lmp, x.edd, on),
                  by=ctx.actor.id, at=now())
    c.flags = rules.flags(c)
    store().contacts.add(c)
    health().looked(ctx, x.patient_id, "changed", f"antenatal contact on pregnancy {x.number}")
    ctx.changed("maternity.pregnancy", resource=x.id)
    return c


def deliver(ctx: Context, key: Any, given: dict[str, Any]) -> e.Pregnancy:
    """The birth: how and where, the mother's blood loss, and each baby, alive or not. Each live baby is registered
    as a patient, named after the mother until the family chooses a name."""
    x = get(ctx, key, lock=True)
    _ongoing(x)
    at = given.get("at") or now()
    if not isinstance(at, datetime) or at > now() + timedelta(minutes=5):
        raise Rejected("at", "not_a_likely_date")
    babies = given.get("babies")
    if not isinstance(babies, list) or not 1 <= len(babies) <= 6:
        raise Rejected("babies", "give_each_baby")
    mother = health().patient(x.container_id, x.patient_id) or {}
    born = at.astimezone(zone(ctx)).date()
    out = []
    for i, b in enumerate(babies):
        if not isinstance(b, dict):
            raise Rejected("babies", "give_each_baby")
        alive = bool(b.get("alive", True))
        baby = {"sex": rules.choice(b.get("sex") or "unknown", "babies", ("female", "male", "unknown"),
                                    "give_each_baby"),
                "weight_g": rules.number(b.get("weight_g"), "babies", 300, 7000),
                "apgar_1": rules.number(b.get("apgar_1"), "babies", 0, 10),
                "apgar_5": rules.number(b.get("apgar_5"), "babies", 0, 10), "alive": alive, "patient": None}
        out.append(baby)
    delivery = {"at": at.isoformat(), "mode": rules.choice(given.get("mode"), "mode", e.MODES, "invalid_delivery_mode"),
                "where": rules.choice(given.get("where") or "facility", "where", e.WHERE, "invalid_birth_place"),
                "blood_loss_ml": rules.number(given.get("blood_loss_ml"), "blood_loss_ml", 0, 10000),
                "complications": rules.text(given.get("complications"), "complications", 2000),
                "by": str(ctx.actor.id), "babies": out}
    for i, baby in enumerate(out):
        if baby["alive"]:
            name = f"Baby of {mother.get('name') or 'mother'}" + (f" ({i + 1})" if len(out) > 1 else "")
            made = health().register(ctx, {"name": name, "sex": baby["sex"], "date_of_birth": born})
            baby["patient"] = str(made["id"])
    x.delivery, x.status = delivery, e.DELIVERED
    store().pregnancies.save(x)
    health().looked(ctx, x.patient_id, "changed", f"delivery on pregnancy {x.number}")
    ctx.emit(Delivered(pregnancy=x.id, container=x.container_id, patient=x.patient_id,
                       babies=[UUID(b["patient"]) for b in out if b["patient"]]))
    ctx.changed("maternity.pregnancy", resource=x.id)
    return x


def end(ctx: Context, key: Any, ending: Any, on: Any, note: Any) -> e.Pregnancy:
    x = get(ctx, key, lock=True)
    _ongoing(x)
    x.ending = rules.choice(ending, "ending", e.ENDINGS, "invalid_ending")
    x.ended_on = _day(on, "on") or _today(ctx)
    x.ending_note = rules.text(note, "note", 2000)
    x.status = e.ENDED
    store().pregnancies.save(x)
    health().looked(ctx, x.patient_id, "changed", f"pregnancy {x.number} ended")
    ctx.changed("maternity.pregnancy", resource=x.id)
    return x


def show(ctx: Context, key: Any) -> tuple[e.Pregnancy, list[e.Contact]]:
    x = get(ctx, key)
    health().looked(ctx, x.patient_id, "viewed", f"pregnancy {x.number}")
    return x, store().contacts.of_pregnancy(x.id)


def names(ctx: Context, pregnancies: list[e.Pregnancy]) -> dict[Any, str]:
    out = {}
    for x in pregnancies:
        if x.patient_id not in out:
            out[x.patient_id] = (health().patient(ctx.container.id, x.patient_id) or {}).get("name", "")
    return out


def due(ctx: Context, within: int) -> list[tuple[e.Pregnancy, date | None, list[str]]]:
    """Ongoing pregnancies whose next contact is due within ``within`` days or overdue, soonest first, with the
    warning signs found at their last contact."""
    today = _today(ctx)
    found = store().pregnancies.of_place(ctx.container.id, [e.ONGOING])
    last: dict[Any, e.Contact] = {}
    for c in store().contacts.of_pregnancies([x.id for x in found]):
        if c.pregnancy_id not in last or c.at > last[c.pregnancy_id].at:
            last[c.pregnancy_id] = c
    out = []
    for x in found:
        c = last.get(x.id)
        when = c.next_due if c else rules.next_contact(x.lmp, x.edd, today - timedelta(days=7))
        if when is None:
            when = x.edd
        if when is not None and when <= today + timedelta(days=within):
            out.append((x, when, c.flags if c else []))
    return sorted(out, key=lambda t: t[1])


def figures(ctx: Context, first: date | None, last: date | None) -> dict[str, Any]:
    tz = zone(ctx)
    last = last or _today(ctx)
    first = first or last - timedelta(days=29)
    if last < first or (last - first).days > 366:
        raise Rejected("last", "invalid_maternity_period")
    every = store().pregnancies.of_place(ctx.container.id, [e.ONGOING, e.DELIVERED, e.ENDED])
    births = [x for x in every if x.status == e.DELIVERED
              and first <= datetime.fromisoformat(x.delivery["at"]).astimezone(tz).date() <= last]
    contacts = store().contacts.of_pregnancies([x.id for x in births])
    babies = [b for x in births for b in x.delivery["babies"]]
    return {"first": first, "last": last, "ongoing": sum(1 for x in every if x.status == e.ONGOING),
            "with_risks": sum(1 for x in every if x.status == e.ONGOING and x.risks),
            "deliveries": len(births), "by_mode": {m: sum(1 for x in births if x.delivery["mode"] == m)
                                                   for m in e.MODES},
            "caesarean_rate": round(100 * sum(1 for x in births if x.delivery["mode"] == "caesarean")
                                    / len(births), 1) if births else None,
            "babies": len(babies), "stillbirths": sum(1 for b in babies if not b["alive"]),
            "low_birth_weight": sum(1 for b in babies if b["weight_g"] is not None and b["weight_g"] < 2500),
            "average_contacts": round(len(contacts) / len(births), 1) if births else None,
            "losses": sum(1 for x in every if x.status == e.ENDED and x.ended_on and first <= x.ended_on <= last
                          and x.ending != "transferred")}


def of_patient(ctx: Context, patient: Any) -> list[e.Pregnancy]:
    pid = as_uuid(patient, "patient")
    if pid is None or health().patient(ctx.container.id, pid) is None:
        raise Refused("no_such_patient")
    health().looked(ctx, pid, "viewed", "pregnancies")
    return [x for x in store().pregnancies.of_patient(pid) if x.container_id == ctx.container.id]


def mine(ctx: Context) -> list[tuple[e.Pregnancy, list[e.Contact]]]:
    out = []
    for pid in health().of_person(ctx.container.id, ctx.actor.id):
        for x in store().pregnancies.of_patient(pid):
            out.append((x, store().contacts.of_pregnancy(x.id)))
    return out
