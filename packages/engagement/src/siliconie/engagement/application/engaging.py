"""What people do with a target: react, rate, bookmark, follow, share and report. Each checks that the person may
see the target and that its owner allows the action, keeps the target's counter in step, and tells whoever
listens."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import Seen, now, refusals, store


def person_of(ctx: Context) -> UUID:
    return ctx.actor.id


def _counter(seen: Seen) -> e.Counter:
    return store().counters.locked(seen.target, seen.place)


def _save(counter: e.Counter) -> None:
    counter.updated_at = now()
    store().counters.save(counter)


def react(ctx: Context, target_type: Any, target_id: Any, kind: Any, value: Any) -> dict[str, Any]:
    """Press a reaction: adds it, takes it away when it was pressed already, or switches to it from another when
    the target allows one each. Answers ``{"action", "counts", "mine"}``."""
    seen = Seen(ctx, target_type, target_id)
    person = person_of(ctx)
    s = store()
    with refusals():
        rules.allow(seen.rules, e.REACT)
        val = rules.reaction_value(seen.rules, kind, value)
    if kind == e.STICKER:
        _usable_sticker(ctx, val, seen.place)
    counter = _counter(seen)  # locked first: two presses at once wait for each other
    mine = s.reactions.mine(seen.target, person)
    with refusals():
        action, away = rules.react(seen.rules, mine, kind, val)
    if away:
        s.reactions.delete([r.id for r in away])
        for r in away:
            rules.count(counter, "reactions", -1, rules.reaction_key(r.kind, r.value))
            if action == "removed":
                ctx.emit(ev.ReactionRemoved(target_type=seen.target.type, target_id=seen.target.id,
                                            container=seen.place, person=person, kind=r.kind, value=r.value))
    if action != "removed":
        s.reactions.add(e.Reaction(id=new_id(), container_id=seen.place, target_type=seen.target.type,
                                   target_id=seen.target.id, person_id=person, kind=kind, value=val,
                                   created_at=now()))
        rules.count(counter, "reactions", 1, rules.reaction_key(kind, val))
        replaced = rules.reaction_key(away[0].kind, away[0].value) if away else ""
        ctx.emit(ev.ReactionAdded(target_type=seen.target.type, target_id=seen.target.id, container=seen.place,
                                  person=person, kind=kind, value=val, replaced=replaced))
    _save(counter)
    ctx.changed("reaction")
    left = s.reactions.mine(seen.target, person)
    return {"action": action, "counts": dict(counter.reactions), "total": counter.reactions_total,
            "mine": [rules.reaction_key(r.kind, r.value) for r in left]}


def _usable_sticker(ctx: Context, sticker_id: str, place: UUID) -> None:
    from . import stickers

    if not stickers.usable(ctx, sticker_id, place):
        raise NotFound(code="sticker_not_found")


def rate(ctx: Context, target_type: Any, target_id: Any, value: Any, review: Any = "",
         criteria: Any = None) -> e.Rating:
    """Rate a target, or change one's rating of it: one each. A hidden rating stays hidden and uncounted."""
    seen = Seen(ctx, target_type, target_id)
    person = person_of(ctx)
    with refusals():
        stars, words, parts = rules.rating(seen.rules, value, review, criteria)
    s = store()
    counter = _counter(seen)
    mine = s.ratings.mine(seen.target, person)
    previous = 0
    if mine is None:
        mine = e.Rating(id=new_id(), container_id=seen.place, target_type=seen.target.type,
                        target_id=seen.target.id, person_id=person, value=stars, review=words, created_at=now(),
                        updated_at=now(), criteria=parts)
        s.ratings.add(mine)
    else:
        previous = mine.value
        if not mine.hidden:
            rules.count(counter, "ratings", -1, str(mine.value))
        mine.value, mine.review, mine.criteria, mine.updated_at = stars, words, parts, now()
        s.ratings.save(mine)
    if not mine.hidden:
        rules.count(counter, "ratings", 1, str(stars))
    _save(counter)
    ctx.changed("rating")
    ctx.emit(ev.RatingSet(target_type=seen.target.type, target_id=seen.target.id, container=seen.place,
                          person=person, value=stars, previous=previous))
    return mine


def unrate(ctx: Context, target_type: Any, target_id: Any) -> None:
    seen = Seen(ctx, target_type, target_id)
    person = person_of(ctx)
    s = store()
    counter = _counter(seen)
    mine = s.ratings.mine(seen.target, person)
    if mine is None:
        raise NotFound(code="rating_not_found")
    s.ratings.delete([mine.id])
    if not mine.hidden:
        rules.count(counter, "ratings", -1, str(mine.value))
    _save(counter)
    ctx.changed("rating")
    ctx.emit(ev.RatingRemoved(target_type=seen.target.type, target_id=seen.target.id, container=seen.place,
                              person=person, value=mine.value))


def bookmark(ctx: Context, target_type: Any, target_id: Any, collection: Any = "") -> e.Bookmark:
    """Keep a target, in a named collection or unfiled. Bookmarking it again moves it to that collection."""
    seen = Seen(ctx, target_type, target_id)
    person = person_of(ctx)
    with refusals():
        rules.allow(seen.rules, e.BOOKMARK)
        where = rules.text(collection, "collection", e.COLLECTION_MAX)
    s = store()
    counter = _counter(seen)
    mine = s.bookmarks.mine(seen.target, person)
    if mine is not None:
        if mine.collection != where:
            mine.collection = where
            s.bookmarks.save(mine)
            ctx.changed("collection")
        return mine
    mine = e.Bookmark(id=new_id(), container_id=seen.place, target_type=seen.target.type, target_id=seen.target.id,
                      person_id=person, collection=where, created_at=now())
    s.bookmarks.add(mine)
    rules.count(counter, "bookmarks", 1)
    _save(counter)
    ctx.changed("bookmark")
    ctx.emit(ev.BookmarkAdded(target_type=seen.target.type, target_id=seen.target.id, container=seen.place,
                              person=person, collection=where))
    return mine


def unbookmark(ctx: Context, target_type: Any, target_id: Any) -> None:
    """Take a bookmark away. A target the person can no longer see can still be taken away."""
    target, place = _own_target(target_type, target_id)
    person = person_of(ctx)
    s = store()
    mine = s.bookmarks.mine(target, person)
    if mine is None:
        raise NotFound(code="bookmark_not_found")
    counter = s.counters.locked(target, mine.container_id)
    s.bookmarks.delete([mine.id])
    rules.count(counter, "bookmarks", -1)
    _save(counter)
    ctx.changed("bookmark")
    ctx.emit(ev.BookmarkRemoved(target_type=target.type, target_id=target.id, container=mine.container_id,
                                person=person))


def follow(ctx: Context, target_type: Any, target_id: Any) -> e.Follow:
    seen = Seen(ctx, target_type, target_id)
    person = person_of(ctx)
    with refusals():
        rules.allow(seen.rules, e.FOLLOW)
    s = store()
    counter = _counter(seen)
    mine = s.follows.mine(seen.target, person)
    if mine is not None:
        return mine
    mine = e.Follow(id=new_id(), container_id=seen.place, target_type=seen.target.type, target_id=seen.target.id,
                    person_id=person, created_at=now())
    s.follows.add(mine)
    rules.count(counter, "follows", 1)
    _save(counter)
    ctx.changed("follow")
    ctx.emit(ev.FollowAdded(target_type=seen.target.type, target_id=seen.target.id, container=seen.place,
                            person=person))
    return mine


def unfollow(ctx: Context, target_type: Any, target_id: Any) -> None:
    target, _ = _own_target(target_type, target_id)
    person = person_of(ctx)
    s = store()
    mine = s.follows.mine(target, person)
    if mine is None:
        raise NotFound(code="follow_not_found")
    counter = s.counters.locked(target, mine.container_id)
    s.follows.delete([mine.id])
    rules.count(counter, "follows", -1)
    _save(counter)
    ctx.changed("follow")
    ctx.emit(ev.FollowRemoved(target_type=target.type, target_id=target.id, container=mine.container_id,
                              person=person))


def _own_target(target_type: Any, target_id: Any) -> tuple[e.Target, None]:
    with refusals():
        return e.Target(rules.target_type(target_type), rules.target_id(target_id)), None


def share(ctx: Context, target_type: Any, target_id: Any, destination_type: Any = "", destination_id: Any = "",
          note: Any = "") -> e.Share:
    """Record that someone shared a target: to another target they may see (such as a thread, whose package
    listens for ``engagement.shared`` and posts it), or outside the platform when no destination is given."""
    seen = Seen(ctx, target_type, target_id)
    person = person_of(ctx)
    with refusals():
        rules.allow(seen.rules, e.SHARE)
        said = rules.text(note, "note", e.NOTE_MAX)
    dest_type = dest_id = ""
    if destination_type or destination_id:
        if not (destination_type and destination_id):
            raise Invalid(fields={"destination_id": "required"})
        try:
            dest = Seen(ctx, destination_type, destination_id)
        except NotFound:
            raise Invalid(fields={"destination_id": "not_found"}) from None
        dest_type, dest_id = dest.target.type, dest.target.id
    s = store()
    counter = _counter(seen)
    item = e.Share(id=new_id(), container_id=seen.place, target_type=seen.target.type, target_id=seen.target.id,
                   person_id=person, destination_type=dest_type, destination_id=dest_id, note=said,
                   created_at=now())
    s.shares.add(item)
    rules.count(counter, "shares", 1)
    _save(counter)
    ctx.changed("share")
    ctx.emit(ev.Shared(share=item.id, target_type=seen.target.type, target_id=seen.target.id, container=seen.place,
                       person=person, destination_type=dest_type, destination_id=dest_id, note=said))
    return item


def report(ctx: Context, target_type: Any, target_id: Any, reason: Any, details: Any = "") -> e.Report:
    """Report a target to its moderators. One open report each: reporting again while one is open is refused."""
    seen = Seen(ctx, target_type, target_id)
    person = person_of(ctx)
    with refusals():
        rules.allow(seen.rules, e.REPORT)
        why, said = rules.report(reason, details)
    s = store()
    counter = _counter(seen)
    if s.reports.open_by(seen.target, person) is not None:
        raise Conflict(code="already_reported")
    item = e.Report(id=new_id(), container_id=seen.place, target_type=seen.target.type, target_id=seen.target.id,
                    reporter_id=person, reason=why, details=said, created_at=now())
    s.reports.add(item)
    rules.count(counter, "reports_open", 1)
    _save(counter)
    ctx.changed("report")
    ctx.emit(ev.ReportFiled(report=item.id, target_type=seen.target.type, target_id=seen.target.id,
                            container=seen.place, reporter=person, reason=why))
    return item
