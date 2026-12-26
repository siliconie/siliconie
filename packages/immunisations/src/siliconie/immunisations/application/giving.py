"""The vaccine schedule, patients on it, doses given, each patient's card, the due list, reminders and figures."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, health, now, reminders, store, zone

REMIND = "immunisations.reminder.send"
REMIND_DAYS = 3  # how long before a dose's day its reminder goes


def _today(ctx: Context) -> date:
    return now().astimezone(zone(ctx)).date()


def set_vaccine(ctx: Context, key: Any, given: dict[str, Any]) -> e.Vaccine:
    vid = as_uuid(key, "id")
    if vid is None:
        v = e.Vaccine(id=new_id(), container_id=ctx.container.id, code="", name="")
    else:
        v = vaccine(ctx, vid)
    if "code" in given or vid is None:
        found_code = rules.code(given.get("code", v.code))
        other = store().vaccines.by_code(ctx.container.id, found_code)
        if other is not None and other.id != v.id:
            raise Refused("vaccine_code_taken")
        v.code = found_code
    if "name" in given or vid is None:
        v.name = rules.text(given.get("name", v.name), "name", 120, needed=True)
    if "weeks" in given or vid is None:
        v.weeks = rules.weeks(given.get("weeks", v.weeks))
    if "active" in given:
        v.active = bool(given["active"])
    (store().vaccines.add if vid is None else store().vaccines.save)(v)
    ctx.changed("immunisations.vaccine", resource=v.id)
    return v


def vaccine(ctx: Context, key: Any) -> e.Vaccine:
    vid = as_uuid(key, "vaccine")
    v = store().vaccines.get(vid) if vid else None
    if v is None or v.container_id != ctx.container.id:
        raise Refused("no_such_vaccine")
    return v


def _patient(ctx: Context, key: Any) -> tuple[UUID, date]:
    pid = as_uuid(key, "patient")
    p = health().patient(ctx.container.id, pid) if pid else None
    if p is None:
        raise Refused("no_such_patient")
    born = p.get("date_of_birth")
    if not born:
        raise Refused("date_of_birth_needed")
    return pid, born if isinstance(born, date) else date.fromisoformat(str(born))


def enrol(ctx: Context, patient: Any) -> e.Enrolment:
    pid, born = _patient(ctx, patient)
    found = store().enrolments.of_patient(ctx.container.id, pid)
    if found is not None:
        return found
    x = e.Enrolment(id=new_id(), container_id=ctx.container.id, patient_id=pid, enrolled_by=ctx.actor.id,
                    enrolled_at=now())
    store().enrolments.add(x)
    health().looked(ctx, pid, "changed", "put on the immunisation schedule")
    _plan(ctx, pid, born)
    ctx.changed("immunisations.card", resource=pid)
    return x


def _plan(ctx: Context, patient: UUID, born: date) -> None:
    """A reminder for each dose not yet given that is due today or later, a few days before its day."""
    tz, today = zone(ctx), _today(ctx)
    for row in rules.card(store().vaccines.of(ctx.container.id), store().doses.of_patient(ctx.container.id, patient),
                          born, today):
        if row["status"] in ("due", "upcoming"):
            at = datetime.combine(row["due_on"] - timedelta(days=REMIND_DAYS), time(8), tz)
            jobs.schedule(REMIND, {"patient": str(patient), "vaccine": str(row["vaccine"]), "dose": row["dose"]},
                          container=ctx.container.id, at=max(at, now()),
                          key=f"immunisations:remind:{patient}:{row['vaccine']}:{row['dose']}")


def give(ctx: Context, given: dict[str, Any]) -> e.Dose:
    pid, born = _patient(ctx, given.get("patient"))
    v = vaccine(ctx, given.get("vaccine"))
    if not v.active:
        raise Refused("vaccine_not_in_use")
    place, today = ctx.container.id, _today(ctx)
    on = given.get("given_on") or today
    if not isinstance(on, date) or on > today or on < born:
        raise Rejected("given_on", "not_a_likely_date")
    doses = [d for d in store().doses.of_patient(place, pid) if d.vaccine_id == v.id and d.status == e.GIVEN]
    n = len(doses) + 1
    if n > len(v.weeks):
        raise Refused("every_dose_given")
    if doses and (on - max(d.given_on for d in doses)).days < e.MIN_GAP_DAYS:
        raise Refused("too_soon_after_last_dose")
    site = str(given.get("site") or "other").strip().lower()
    if site not in e.SITES:
        raise Rejected("site", "invalid_site")
    d = e.Dose(id=new_id(), container_id=place, patient_id=pid, vaccine_id=v.id, code=v.code, dose=n, given_on=on,
               batch=rules.text(given.get("batch"), "batch", 40), site=site,
               notes=rules.text(given.get("notes"), "notes", 1000), by=ctx.actor.id, at=now())
    store().doses.add(d)
    if store().enrolments.of_patient(place, pid) is None:
        store().enrolments.add(e.Enrolment(id=new_id(), container_id=place, patient_id=pid,
                                           enrolled_by=ctx.actor.id, enrolled_at=now()))
        _plan(ctx, pid, born)
    health().looked(ctx, pid, "changed", f"{v.code} dose {n} given")
    ctx.changed("immunisations.card", resource=pid)
    return d


def void(ctx: Context, key: Any, reason: Any) -> e.Dose:
    """A dose recorded in error: the last given of its vaccine only, so the doses stay in order."""
    did = as_uuid(key, "id")
    d = store().doses.locked(did) if did else None
    if d is None or d.container_id != ctx.container.id:
        raise Refused("no_such_dose")
    if d.status != e.GIVEN:
        raise Refused("dose_voided")
    later = [x for x in store().doses.of_patient(d.container_id, d.patient_id)
             if x.vaccine_id == d.vaccine_id and x.status == e.GIVEN and x.dose > d.dose]
    if later:
        raise Refused("later_dose_given")
    d.void_reason = rules.text(reason, "reason", 300, needed=True)
    d.status = e.VOIDED
    store().doses.save(d)
    health().looked(ctx, d.patient_id, "changed", f"{d.code} dose {d.dose} voided")
    ctx.changed("immunisations.card", resource=d.patient_id)
    return d


def card(ctx: Context, patient: Any, *, log: bool = True) -> tuple[UUID, list[dict[str, Any]], list[e.Dose]]:
    pid, born = _patient(ctx, patient)
    doses = store().doses.of_patient(ctx.container.id, pid)
    if log:
        health().looked(ctx, pid, "viewed", "immunisation card")
    return pid, rules.card(store().vaccines.of(ctx.container.id), doses, born, _today(ctx)), doses


def due(ctx: Context, within: int) -> list[dict[str, Any]]:
    """Patients on the schedule with doses overdue or due within ``within`` days, most overdue first."""
    place, today = ctx.container.id, _today(ctx)
    vaccines = store().vaccines.of(place)
    on = store().enrolments.of_place(place)
    doses = store().doses.of_patients(place, [x.patient_id for x in on])
    out = []
    for x in on:
        p = health().patient(place, x.patient_id) or {}
        born = p.get("date_of_birth")
        if not born:
            continue
        born = born if isinstance(born, date) else date.fromisoformat(str(born))
        rows = [r for r in rules.card(vaccines, [d for d in doses if d.patient_id == x.patient_id], born, today)
                if r["status"] != "given" and r["due_on"] <= today + timedelta(days=within)]
        if rows:
            out.append({"patient": x.patient_id, "patient_name": p.get("name", ""), "date_of_birth": born,
                        "doses": [{"code": r["code"], "dose": r["dose"], "due_on": r["due_on"],
                                   "status": r["status"]} for r in rows],
                        "first_due": min(r["due_on"] for r in rows)})
    return sorted(out, key=lambda r: r["first_due"])


def remind(ctx: Context, patient: Any, vaccine_key: Any, dose: int) -> str:
    """A planned reminder: sent only if the dose is still not given and the record is linked to someone."""
    pid = as_uuid(patient, "patient")
    v = store().vaccines.get(as_uuid(vaccine_key, "vaccine"))
    if pid is None or v is None or v.container_id != ctx.container.id or not v.active:
        return "gone"
    if any(d.vaccine_id == v.id and d.dose == dose and d.status == e.GIVEN
           for d in store().doses.of_patient(ctx.container.id, pid)):
        return "given"
    person = health().person_of(ctx.container.id, pid)
    if person is None:
        return "nobody"
    p = health().patient(ctx.container.id, pid) or {}
    for r in reminders():
        r.remind(ctx, person, p.get("name", ""), v.name, dose)
    return "sent"


def figures(ctx: Context, first: date | None, last: date | None) -> dict[str, Any]:
    place, today = ctx.container.id, _today(ctx)
    last = last or today
    first = first or last - timedelta(days=29)
    if last < first or (last - first).days > 366:
        raise Rejected("last", "invalid_immunisation_period")
    given = [d for d in store().doses.given_between(place, first, last) if d.status == e.GIVEN]
    behind = up_to_date = 0
    vaccines = store().vaccines.of(place)
    on = store().enrolments.of_place(place)
    doses = store().doses.of_patients(place, [x.patient_id for x in on])
    for x in on:
        born = (health().patient(place, x.patient_id) or {}).get("date_of_birth")
        if not born:
            continue
        born = born if isinstance(born, date) else date.fromisoformat(str(born))
        rows = rules.card(vaccines, [d for d in doses if d.patient_id == x.patient_id], born, today)
        if any(r["status"] == "overdue" for r in rows):
            behind += 1
        else:
            up_to_date += 1
    by_vaccine: dict[str, int] = {}
    for d in given:
        by_vaccine[d.code] = by_vaccine.get(d.code, 0) + 1
    return {"first": first, "last": last, "doses_given": len(given), "by_vaccine": by_vaccine,
            "on_schedule": len(on), "up_to_date": up_to_date, "behind": behind,
            "up_to_date_rate": round(100 * up_to_date / (up_to_date + behind), 1) if up_to_date + behind else None}


def mine(ctx: Context) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    out = []
    for pid in health().of_person(ctx.container.id, ctx.actor.id):
        p = health().patient(ctx.container.id, pid) or {}
        if p.get("date_of_birth"):
            out.append((p, card(ctx, pid, log=False)[1]))
    return out
