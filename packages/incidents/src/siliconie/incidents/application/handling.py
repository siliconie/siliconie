"""Reporting incidents, investigating them, following up, and reporting to the authorities."""
from __future__ import annotations

from collections import Counter as Tally
from datetime import date, datetime, time, timedelta
from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import ActionGiven, Closed, LeadGiven, Reported
from .ports import as_uuid, local_today, members, now, store, zone


def _threshold(ctx: Context) -> int:
    try:
        return int(ctx.settings("incidents.report_after_days") or 3)
    except (TypeError, ValueError):
        return 3


def _when(ctx: Context, value: Any) -> datetime:
    if isinstance(value, datetime):
        at = value
    else:
        try:
            at = datetime.fromisoformat(str(value))
        except ValueError:
            raise Rejected("happened_at", "invalid_date") from None
    if at.tzinfo is None:
        at = at.replace(tzinfo=zone(ctx))
    if at > now() + timedelta(minutes=5):
        raise Rejected("happened_at", "happened_in_the_future")
    return at


def report(ctx: Context, given: dict[str, Any]) -> e.Incident:
    """Anyone at the place reports what happened. It is numbered and, if it must be, marked for the authorities."""
    if not members().in_place(ctx.container.id, ctx.actor.id):
        raise Refused("not_your_place")
    about = given.get("about")
    if about is not None and (not isinstance(about, dict) or not str(about.get("kind") or "").strip()
                              or as_uuid(about.get("id"), "about") is None):
        raise Rejected("about", "invalid_about")
    at = now()
    i = e.Incident(id=new_id(), container_id=ctx.container.id,
                   number=f"INC-{at.year}-{store().counters.next(ctx.container.id, at.year):05d}",
                   kind=rules.choice(given.get("kind"), "kind", e.KINDS, "invalid_incident_kind"),
                   severity=rules.choice(given.get("severity") or "minor", "severity", e.SEVERITIES,
                                         "invalid_incident_severity"),
                   happened_at=_when(ctx, given.get("happened_at") or at),
                   location=rules.text(given.get("location"), "location", 200, needed=True),
                   description=rules.text(given.get("description"), "description", 5000, needed=True),
                   immediate_action=rules.text(given.get("immediate_action"), "immediate_action", 2000),
                   about={"kind": str(about["kind"]).strip(), "id": str(as_uuid(about["id"], "about"))}
                   if about else {},
                   people=rules.people(given.get("people") or []), photos=rules.photos(given.get("photos") or []),
                   reported_by=ctx.actor.id, reported_at=at)
    i.reportable = rules.must_report(i, _threshold(ctx))
    store().incidents.add(i)
    ctx.emit(Reported(incident=i.id, container=i.container_id, kind=i.kind, severity=i.severity,
                      reportable=i.reportable))
    ctx.changed("incidents.incident", resource=i.id)
    return i


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Incident:
    iid = as_uuid(key, "id")
    i = (store().incidents.locked(iid) if lock else store().incidents.get(iid)) if iid else None
    if i is None or i.container_id != ctx.container.id:
        raise Refused("no_such_incident")
    return i


def _open(i: e.Incident) -> None:
    if i.status == e.CLOSED:
        raise Refused("incident_closed")


def change(ctx: Context, key: Any, given: dict[str, Any]) -> e.Incident:
    """Staff correct what was reported: kind, severity, people involved. Whether it must be reported is worked out
    again, and it never stops being reportable once it was."""
    i = get(ctx, key, lock=True)
    _open(i)
    if "kind" in given:
        i.kind = rules.choice(given["kind"], "kind", e.KINDS, "invalid_incident_kind")
    if "severity" in given:
        i.severity = rules.choice(given["severity"], "severity", e.SEVERITIES, "invalid_incident_severity")
    if "people" in given:
        i.people = rules.people(given["people"])
    for name, most in (("location", 200), ("description", 5000), ("immediate_action", 2000)):
        if name in given:
            setattr(i, name, rules.text(given[name], name, most, needed=name != "immediate_action"))
    if "photos" in given:
        i.photos = rules.photos(given["photos"])
    i.reportable = i.reportable or rules.must_report(i, _threshold(ctx))
    store().incidents.save(i)
    ctx.changed("incidents.incident", resource=i.id)
    return i


def investigate(ctx: Context, key: Any, lead: Any, given: dict[str, Any]) -> e.Incident:
    i = get(ctx, key, lock=True)
    _open(i)
    if lead is not None:
        who = as_uuid(lead, "lead")
        if who is None or not members().in_place(i.container_id, who):
            raise Rejected("lead", "not_in_this_place")
        if who != i.lead_id:
            i.lead_id = who
            ctx.emit(LeadGiven(incident=i.id, container=i.container_id, lead=who))
    if "findings" in given:
        i.findings = rules.text(given["findings"], "findings", 5000)
    if "root_cause" in given:
        i.root_cause = rules.choice(given["root_cause"], "root_cause", e.CAUSES, "invalid_root_cause")
    if "causes" in given:
        i.causes = rules.text(given["causes"], "causes", 3000)
    i.status = e.INVESTIGATING
    store().incidents.save(i)
    ctx.changed("incidents.incident", resource=i.id)
    return i


def add_action(ctx: Context, key: Any, title: Any, owner: Any, due: Any) -> e.Incident:
    i = get(ctx, key, lock=True)
    _open(i)
    who = as_uuid(owner, "owner")
    if who is None or not members().in_place(i.container_id, who):
        raise Rejected("owner", "not_in_this_place")
    try:
        d = due if isinstance(due, date) else date.fromisoformat(str(due)) if due else None
    except ValueError:
        raise Rejected("due_on", "invalid_date") from None
    if d is not None and d < local_today(ctx):
        raise Rejected("due_on", "due_before_today")
    if len(i.actions) >= 50:
        raise Rejected("title", "too_many_actions")
    t = rules.text(title, "title", 300, needed=True)
    i.actions = [*i.actions, {"id": str(new_id()), "title": t, "owner": str(who),
                              "due_on": d.isoformat() if d else None, "done_at": None, "note": ""}]
    if i.status == e.REPORTED:
        i.status = e.INVESTIGATING
    store().incidents.save(i)
    ctx.emit(ActionGiven(incident=i.id, container=i.container_id, owner=who, title=t))
    ctx.changed("incidents.incident", resource=i.id)
    return i


def finish_action(ctx: Context, key: Any, action: Any, note: Any, *, own: bool = False) -> e.Incident:
    iid = as_uuid(key, "id")
    i = store().incidents.locked(iid) if iid else None
    if i is None or (not own and i.container_id != ctx.container.id):
        raise Refused("no_such_incident")
    _open(i)
    aid = str(as_uuid(action, "action"))
    for n, a in enumerate(i.actions):
        if a["id"] == aid and (not own or a["owner"] == str(ctx.actor.id)):
            if a["done_at"]:
                raise Refused("incident_action_done")
            i.actions[n] = {**a, "done_at": now().isoformat(), "note": rules.text(note, "note", 1000, needed=True)}
            store().incidents.save(i)
            ctx.changed("incidents.incident", resource=i.id)
            return i
    raise Refused("no_such_incident_action" if not own else "no_such_incident")


def to_authority(ctx: Context, key: Any, authority: Any, reference: Any, on: Any) -> e.Incident:
    i = get(ctx, key, lock=True)
    try:
        d = on if isinstance(on, date) else date.fromisoformat(str(on)) if on else local_today(ctx)
    except ValueError:
        raise Rejected("reported_on", "invalid_date") from None
    if d > local_today(ctx):
        raise Rejected("reported_on", "day_in_the_future")
    i.authority = rules.text(authority, "authority", 160, needed=True)
    i.authority_reference = rules.text(reference, "reference", 80)
    i.authority_reported_on = d
    i.reportable = True
    store().incidents.save(i)
    ctx.changed("incidents.incident", resource=i.id)
    return i


def close(ctx: Context, key: Any) -> e.Incident:
    """Close it once its actions are done; a serious one needs findings and a root cause, and a reportable one
    needs saying when it was reported to the authorities."""
    i = get(ctx, key, lock=True)
    _open(i)
    if any(not a["done_at"] for a in i.actions):
        raise Refused("incident_actions_open")
    if (i.severity in e.SERIOUS or i.reportable) and not (i.findings and i.root_cause):
        raise Refused("incident_not_investigated")
    if i.reportable and i.authority_reported_on is None:
        raise Refused("incident_not_reported")
    i.status, i.closed_by, i.closed_at = e.CLOSED, ctx.actor.id, now()
    store().incidents.save(i)
    ctx.emit(Closed(incident=i.id, container=i.container_id, reporter=i.reported_by))
    ctx.changed("incidents.incident", resource=i.id)
    return i


def figures(ctx: Context, first: Any, last: Any, hours: Any) -> dict[str, Any]:
    """Over a period: counts by kind and severity, lost-time incidents and days lost, open and reportable, and
    the lost-time injury frequency rate per million hours worked when the hours are given."""
    try:
        end = date.fromisoformat(str(last)) if last else local_today(ctx)
        start = date.fromisoformat(str(first)) if first else end.replace(day=1)
    except ValueError:
        raise Rejected("first", "invalid_date") from None
    if start > end or (end - start).days > 3660:
        raise Rejected("first", "invalid_period")
    tz = zone(ctx)
    rows = store().incidents.of(ctx.container.id, status=None, kind=None,
                                start=datetime.combine(start, time.min, tz),
                                end=datetime.combine(end + timedelta(days=1), time.min, tz))
    lti = [i for i in rows if rules.lost_time(i) > 0]
    out: dict[str, Any] = {
        "first": start, "last": end, "incidents": len(rows), "by_kind": dict(sorted(Tally(i.kind for i in rows).items())),
        "by_severity": {s: n for s in e.SEVERITIES if (n := sum(1 for i in rows if i.severity == s))},
        "near_misses": sum(1 for i in rows if i.kind == "near_miss"), "lost_time_incidents": len(lti),
        "days_lost": sum(rules.lost_time(i) for i in rows), "open": sum(1 for i in rows if i.status != e.CLOSED),
        "reportable": sum(1 for i in rows if i.reportable),
        "not_yet_reported": sum(1 for i in rows if i.reportable and i.authority_reported_on is None),
        "root_causes": dict(sorted(Tally(i.root_cause for i in rows if i.root_cause).items())),
        "ltifr": None,
    }
    if hours not in (None, ""):
        try:
            h = float(hours)
        except (TypeError, ValueError):
            raise Rejected("hours", "invalid_hours_worked") from None
        if h <= 0:
            raise Rejected("hours", "invalid_hours_worked")
        out["ltifr"] = round(len(lti) * 1_000_000 / h, 2)
    return out


def mine(ctx: Context) -> list[e.Incident]:
    return store().incidents.by(ctx.container.id, ctx.actor.id)
