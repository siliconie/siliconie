"""Sites and their daily logs: written through the day, signed by whoever ran the site, countersigned by someone
else, then kept as written with remarks added after. A day in the future can't be logged."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Returned, Signed
from .ports import as_uuid, local_today, members, now, store


def set_site(ctx: Context, key: Any, given: dict[str, Any]) -> e.Site:
    sid = as_uuid(key, "id")
    if sid is None:
        s = e.Site(id=new_id(), container_id=ctx.container.id, name="", created_at=now())
    else:
        s = site(ctx, sid)
    if "name" in given or sid is None:
        s.name = rules.text(given.get("name", s.name), "name", 120, needed=True)
    for name, most in (("code", 40), ("address", 300)):
        if name in given:
            setattr(s, name, rules.text(given[name], name, most))
    if "project" in given:
        s.project_id = as_uuid(given["project"], "project")
    if "manager" in given:
        who = as_uuid(given["manager"], "manager")
        if who is not None and not members().in_place(ctx.container.id, who):
            raise Rejected("manager", "not_in_this_place")
        s.manager_id = who
    if "active" in given:
        s.active = bool(given["active"])
    (store().sites.add if sid is None else store().sites.save)(s)
    ctx.changed("sitelogs.site", resource=s.id)
    return s


def site(ctx: Context, key: Any) -> e.Site:
    s = store().sites.get(as_uuid(key, "site")) if key else None
    if s is None or s.container_id != ctx.container.id:
        raise Refused("no_such_work_site")
    return s


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Log:
    lid = as_uuid(key, "id")
    x = (store().logs.locked(lid) if lock else store().logs.get(lid)) if lid else None
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_log")
    return x


def write(ctx: Context, site_id: Any, day: Any, given: dict[str, Any]) -> e.Log:
    """Start or change the site's log for a day, while it is a draft."""
    s = site(ctx, site_id)
    if not s.active:
        raise Refused("site_closed")
    try:
        d = day if isinstance(day, date) else date.fromisoformat(str(day)) if day else local_today(ctx)
    except ValueError:
        raise Rejected("day", "invalid_date") from None
    if d > local_today(ctx):
        raise Rejected("day", "day_in_the_future")
    log = store().logs.on(s.id, d)
    fresh = log is None
    if fresh:
        log = e.Log(id=new_id(), container_id=s.container_id, site_id=s.id, day=d, written_by=ctx.actor.id)
    else:
        log = store().logs.locked(log.id)
        if log.status != e.DRAFT:
            raise Refused(f"log_{log.status}")
    rules.apply(log, given)
    (store().logs.add if fresh else store().logs.save)(log)
    ctx.changed("sitelogs.log", resource=log.id)
    return log


def sign(ctx: Context, key: Any) -> e.Log:
    log = get(ctx, key, lock=True)
    if log.status != e.DRAFT:
        raise Refused(f"log_{log.status}")
    if not (log.workforce or log.work or log.notes):
        raise Refused("log_is_empty")
    log.status, log.signed_by, log.signed_at = e.SIGNED, ctx.actor.id, now()
    store().logs.save(log)
    ctx.emit(Signed(log=log.id, site=log.site_id, container=log.container_id, day=log.day))
    ctx.changed("sitelogs.log", resource=log.id)
    return log


def countersign(ctx: Context, key: Any) -> e.Log:
    log = get(ctx, key, lock=True)
    if log.status != e.SIGNED:
        raise Refused("log_not_signed" if log.status == e.DRAFT else f"log_{log.status}")
    if log.signed_by == ctx.actor.id:
        raise Refused("countersign_someone_elses_log")
    log.status, log.countersigned_by, log.countersigned_at = e.COUNTERSIGNED, ctx.actor.id, now()
    store().logs.save(log)
    ctx.changed("sitelogs.log", resource=log.id)
    return log


def send_back(ctx: Context, key: Any, reason: Any) -> e.Log:
    log = get(ctx, key, lock=True)
    if log.status != e.SIGNED:
        raise Refused("log_not_signed" if log.status == e.DRAFT else f"log_{log.status}")
    if log.signed_by == ctx.actor.id:
        raise Refused("countersign_someone_elses_log")
    log.returned = rules.text(reason, "reason", 500, needed=True)
    signer = log.signed_by
    log.status, log.signed_by, log.signed_at = e.DRAFT, None, None
    store().logs.save(log)
    if signer is not None:
        ctx.emit(Returned(log=log.id, site=log.site_id, container=log.container_id, to=signer))
    ctx.changed("sitelogs.log", resource=log.id)
    return log


def remark(ctx: Context, key: Any, text: Any) -> e.Log:
    log = get(ctx, key, lock=True)
    if log.status == e.DRAFT:
        raise Refused("log_is_a_draft")
    log.remarks = [*log.remarks, {"by": str(ctx.actor.id), "at": now().isoformat(),
                                  "text": rules.text(text, "text", 2000, needed=True)}]
    store().logs.save(log)
    ctx.changed("sitelogs.log", resource=log.id)
    return log


def between(ctx: Context, site_id: Any, first: Any, last: Any) -> tuple[e.Site, list[e.Log], date, date]:
    s = site(ctx, site_id)
    try:
        end = date.fromisoformat(str(last)) if last else local_today(ctx)
        start = date.fromisoformat(str(first)) if first else end - timedelta(days=30)
    except ValueError:
        raise Rejected("first", "invalid_date") from None
    if start > end or (end - start).days > 366:
        raise Rejected("first", "invalid_period")
    return s, store().logs.between(s.id, start, end), start, end


def summary(logs: list[e.Log], start: date, end: date) -> dict[str, Any]:
    """Across the logs: days logged and missing, man-days by trade, equipment hours, delay hours by cause, rain."""
    trades: dict[str, int] = defaultdict(int)
    delays: dict[str, float] = defaultdict(float)
    working = idle = rain = 0.0
    for x in logs:
        for w in x.workforce:
            trades[w["trade"]] += w["count"]
        for q in x.equipment:
            working += q["hours"]
            idle += q["idle_hours"]
        for d in x.delays:
            delays[d["cause"]] += d["hours"]
        rain += float(x.weather.get("rain_mm") or 0)
    logged = {x.day for x in logs}
    missing = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)
               if start + timedelta(days=i) not in logged]
    return {"first": start, "last": end, "days_logged": len(logged), "missing": missing,
            "countersigned": sum(1 for x in logs if x.status == e.COUNTERSIGNED),
            "man_days": dict(sorted(trades.items())), "man_days_total": sum(trades.values()),
            "equipment_hours": round(working, 1), "idle_hours": round(idle, 1),
            "delay_hours": {k: round(v, 1) for k, v in sorted(delays.items())},
            "rain_mm": round(rain, 1)}


def waiting(ctx: Context) -> list[e.Log]:
    return store().logs.unsigned(ctx.container.id, e.SIGNED)
