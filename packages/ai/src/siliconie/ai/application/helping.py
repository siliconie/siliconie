"""Asking AI for help. A place switches AI on and chooses which tasks it allows; a person agrees before AI reads
anything they give it; each request is counted against an hourly limit per person and a monthly one per place. The
answer is kept as a draft labelled as made with AI, which changes nothing until the person applies it."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import Applied, Asked
from .ports import Ask, NotSetUp, Unavailable, as_uuid, now, providers, store


def _person(ctx: Context) -> Any:
    if ctx.actor is None or getattr(ctx.actor, "kind", "") != "person":
        raise Refused("people_only")
    return ctx.actor.id


# -- consent --------------------------------------------------------------------------------------------------------
def consent_of(ctx: Context) -> e.Consent | None:
    return store().consents.of(_person(ctx), ctx.container.id)


def agree(ctx: Context) -> e.Consent:
    person = _person(ctx)
    c = store().consents.of(person, ctx.container.id)
    if c is None:
        c = e.Consent(id=new_id(), person_id=person, container_id=ctx.container.id, granted_at=now())
        store().consents.add(c)
    elif not c.active:
        c.granted_at, c.revoked_at = now(), None
        store().consents.save(c)
    ctx.changed("ai.consent", resource=c.id)
    return c


def take_back(ctx: Context) -> e.Consent:
    c = consent_of(ctx)
    if c is None or not c.active:
        raise Refused("no_consent")
    c.revoked_at = now()
    store().consents.save(c)
    ctx.changed("ai.consent", resource=c.id)
    return c


# -- the place's choices ---------------------------------------------------------------------------------------------
def allowed_tasks(ctx: Context) -> list[str]:
    if not ctx.settings("ai.enabled"):
        return []
    chosen = ctx.settings("ai.tasks")
    return [t for t in e.TASKS if not isinstance(chosen, list) or t in chosen]


def order(ctx: Context) -> list[str]:
    """The providers asked here, in order: the place's choice, then the rest installed."""
    installed = providers()
    chosen = ctx.settings("ai.providers")
    first = [str(n) for n in chosen if str(n) in installed] if isinstance(chosen, list) else []
    return first + sorted(n for n in installed if n not in first)


def ready(ctx: Context) -> list[dict[str, Any]]:
    found = providers()
    return [{"name": n, "label": str(found[n].label or n), "ready": bool(found[n].ready(ctx))} for n in order(ctx)]


# -- asking ----------------------------------------------------------------------------------------------------------
def ask(ctx: Context, given: dict[str, Any]) -> e.Draft:
    person = _person(ctx)
    task = str(given.get("task") or "")
    if task not in e.TASKS:
        rules.build(task, "", "")  # names the bad task
    if not ctx.settings("ai.enabled"):
        raise Refused("ai_off_here")
    if task not in allowed_tasks(ctx):
        raise Refused("task_not_allowed")
    c = store().consents.of(person, ctx.container.id)
    if c is None or not c.active:
        raise Refused("consent_needed")
    text = rules.text(given.get("text"), "text", e.MOST_TEXT)
    instruction = rules.text(given.get("instruction"), "instruction", e.MOST_INSTRUCTION)
    language = rules.text(given.get("language"), "language", 40)
    choices = rules.labels(given.get("labels")) if task == e.CLASSIFY else None
    pictures = rules.images(given.get("images")) if task == e.READ else ()
    system, prompt = rules.build(task, text, instruction, language=language, choices=choices,
                                 pictures=len(pictures))

    at = now()
    hourly = int(ctx.settings("ai.person_hourly") or 20)
    if store().drafts.count(ctx.container.id, at - timedelta(hours=1), person=person) >= hourly:
        raise Refused("ai_hourly_limit")
    month = at.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if store().drafts.count(ctx.container.id, month) >= int(ctx.settings("ai.place_monthly") or 2000):
        raise Refused("monthly_limit_reached")

    d = e.Draft(id=new_id(), container_id=ctx.container.id, person_id=person, task=task, instruction=instruction,
                subject_kind=rules.text(given.get("subject_kind"), "subject_kind", 60),
                subject_id=rules.text(given.get("subject_id"), "subject_id", 100), input_chars=len(text),
                created_at=at)
    question = Ask(system=system, prompt=prompt, max_tokens=int(ctx.settings("ai.max_tokens") or 4000),
                   images=pictures)
    found, tried = providers(), []
    for name in order(ctx):
        p = found[name]
        try:
            if not p.ready(ctx):
                continue
            answer = p.answer(ctx, question)
        except NotSetUp:
            continue
        except Unavailable as exc:
            tried.append(f"{name}: {str(exc)[:120]}")
            continue
        d.provider, d.model = name, answer.model[:100]
        d.tokens_in, d.tokens_out = int(answer.tokens_in or 0), int(answer.tokens_out or 0)
        if answer.stop == "refused":
            d.status, d.error = e.FAILED, "refused"
        else:
            d.output = answer.text.strip()
            if task == e.CLASSIFY:
                d.output = rules.chosen_label(d.output, choices or [])
            if not d.output:
                d.status, d.error = e.FAILED, "no_answer"
            elif answer.stop == "cut_off":
                d.error = "cut_off"
        break
    else:
        d.status = e.FAILED
        d.error = ("unavailable: " + "; ".join(tried))[:500] if tried else "not_set_up"
    store().drafts.add(d)
    ctx.emit(Asked(draft=d.id, container=d.container_id, task=task, status=d.status, provider=d.provider))
    ctx.changed("ai.draft", resource=d.id)
    return d


def mine(ctx: Context, draft_id: Any) -> e.Draft:
    d = store().drafts.get(as_uuid(draft_id, "id"))
    if d is None or d.container_id != ctx.container.id or d.person_id != _person(ctx):
        raise Refused("no_such_draft")
    return d


def apply(ctx: Context, draft_id: Any) -> e.Draft:
    """The person takes the draft: what they do with it next is theirs."""
    d = mine(ctx, draft_id)
    if d.status != e.READY:
        raise Refused("draft_not_ready")
    d.status, d.applied_at, d.applied_by = e.APPLIED, now(), ctx.actor.id
    store().drafts.save(d)
    ctx.emit(Applied(draft=d.id, container=d.container_id, subject_kind=d.subject_kind, subject_id=d.subject_id))
    ctx.changed("ai.draft", resource=d.id)
    return d


def discard(ctx: Context, draft_id: Any) -> e.Draft:
    d = mine(ctx, draft_id)
    if d.status not in (e.READY, e.FAILED):
        raise Refused("draft_not_ready")
    d.status = e.DISCARDED
    store().drafts.save(d)
    ctx.changed("ai.draft", resource=d.id)
    return d


def usage(ctx: Context) -> dict[str, Any]:
    at = now()
    month = at.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return {"since": month, "requests": store().drafts.count(ctx.container.id, month),
            "limit": int(ctx.settings("ai.place_monthly") or 2000),
            "by_provider": store().drafts.totals(ctx.container.id, month)}
