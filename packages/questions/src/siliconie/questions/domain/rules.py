"""Questions' rules: what each kind's options and key look like, and marking an answer against the key."""
from __future__ import annotations

import random
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

MOST_OPTIONS = 12


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def tags(raw: Any) -> list[str]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list) or len(raw) > 10:
        raise Rejected("tags", "too_many_question_tags")
    out = []
    for t in raw:
        t = " ".join(str(t).split()).casefold()[:40]
        if t and t not in out:
            out.append(t)
    return out


def number(value: Any, field: str) -> Decimal:
    try:
        found = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite():
        raise Rejected(field, "invalid")
    return found


def _options(raw: Any, *, low: int = 2, sides: bool = False) -> list[dict[str, str]]:
    if not isinstance(raw, list) or not low <= len(raw) <= MOST_OPTIONS * (2 if sides else 1):
        raise Rejected("options", "invalid_options")
    out, seen = [], set()
    for i, o in enumerate(raw):
        o = o if isinstance(o, dict) else {"label": o}
        oid = text(o.get("id") or (chr(ord("a") + i) if i < 26 else str(i)), "options", 20, needed=True)
        if oid in seen:
            raise Rejected("options", "invalid_options")
        seen.add(oid)
        item = {"id": oid, "label": text(o.get("label"), "options", 500, needed=True)}
        if sides:
            if o.get("side") not in ("left", "right"):
                raise Rejected("options", "invalid_options")
            item["side"] = o["side"]
        out.append(item)
    return out


def shape(kind: str, options: Any, key: Any) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Check a question's options and key for its kind; return them cleaned."""
    if kind not in e.KINDS:
        raise Rejected("kind", "invalid_question_kind")
    key = key if isinstance(key, dict) else {}
    if kind in (e.SINGLE, e.MULTIPLE):
        opts = _options(options)
        ids = [o["id"] for o in opts]
        if kind == e.SINGLE:
            if key.get("answer") not in ids:
                raise Rejected("key", "answer_not_an_option")
            return opts, {"answer": key["answer"]}
        answers = key.get("answers")
        if not isinstance(answers, list) or not answers or any(a not in ids for a in answers):
            raise Rejected("key", "answer_not_an_option")
        return opts, {"answers": list(dict.fromkeys(answers)), "partial": bool(key.get("partial"))}
    if kind == e.TRUE_FALSE:
        if not isinstance(key.get("answer"), bool):
            raise Rejected("key", "answer_true_or_false")
        return [], {"answer": key["answer"]}
    if kind == e.SHORT:
        accept = key.get("accept")
        if isinstance(accept, str):
            accept = [accept]
        if not isinstance(accept, list) or not 1 <= len(accept) <= 20:
            raise Rejected("key", "accept_some_answers")
        accept = [text(a, "key", 200, needed=True) for a in accept]
        return [], {"accept": accept, "case": bool(key.get("case")), "punctuation": bool(key.get("punctuation"))}
    if kind == e.NUMBER:
        answer = number(key.get("answer"), "key")
        tolerance = number(key.get("tolerance") or 0, "key")
        if tolerance < 0:
            raise Rejected("key", "invalid")
        return [], {"answer": str(answer), "tolerance": str(tolerance)}
    if kind == e.ORDER:
        opts = _options(options)
        order = key.get("order") or [o["id"] for o in opts]
        if sorted(order) != sorted(o["id"] for o in opts):
            raise Rejected("key", "order_every_option")
        return opts, {"order": list(order), "partial": bool(key.get("partial"))}
    if kind == e.MATCH:
        opts = _options(options, low=4, sides=True)
        left = {o["id"] for o in opts if o["side"] == "left"}
        right = {o["id"] for o in opts if o["side"] == "right"}
        pairs = key.get("pairs")
        if (not isinstance(pairs, dict) or set(pairs) != left or not set(pairs.values()) <= right
                or len(left) < 2):
            raise Rejected("key", "match_every_left")
        return opts, {"pairs": dict(pairs), "partial": bool(key.get("partial"))}
    return [], {"guide": text(key.get("guide"), "key", 2000)}


def _plain(value: str, *, case: bool, punctuation: bool) -> str:
    said = unicodedata.normalize("NFKC", value)
    if not punctuation:
        said = re.sub(r"[^\w\s]", "", said)
    said = " ".join(said.split())
    return said if case else said.casefold()


def check(q: e.Question, response: Any, worth: Decimal | None = None) -> dict[str, Any]:
    """Mark an answer: {"answered", "correct", "points", "needs_marking"}. A written answer waits for a person."""
    worth = q.points if worth is None else worth
    r = response if isinstance(response, dict) else {}
    k = q.key
    share: Decimal | None = None
    try:
        if q.kind == e.WRITTEN:
            said = str(r.get("text") or "").strip()
            return {"answered": bool(said), "correct": None, "points": None if said else Decimal(0),
                    "needs_marking": bool(said)}
        if q.kind in (e.SINGLE, e.TRUE_FALSE):
            got = r.get("choice") if q.kind == e.SINGLE else r.get("answer")
            if got is None:
                share = None
            else:
                share = Decimal(1) if got == k["answer"] else Decimal(0)
        elif q.kind == e.MULTIPLE:
            got = r.get("choices")
            if isinstance(got, list) and got:
                want, said = set(k["answers"]), set(got)
                if k.get("partial"):
                    right, wrong = len(said & want), len(said - want)
                    share = max(Decimal(0), Decimal(right - wrong) / len(want))
                else:
                    share = Decimal(1) if said == want else Decimal(0)
        elif q.kind == e.SHORT:
            said = str(r.get("text") or "")
            if said.strip():
                plain = _plain(said, case=k.get("case", False), punctuation=k.get("punctuation", False))
                share = Decimal(1) if any(plain == _plain(a, case=k.get("case", False),
                                                          punctuation=k.get("punctuation", False))
                                          for a in k["accept"]) else Decimal(0)
        elif q.kind == e.NUMBER:
            if r.get("number") not in (None, ""):
                got = number(r["number"], "number")
                share = Decimal(1) if abs(got - Decimal(k["answer"])) <= Decimal(k["tolerance"]) else Decimal(0)
        elif q.kind == e.ORDER:
            got = r.get("order")
            if isinstance(got, list) and got:
                want = k["order"]
                if k.get("partial"):
                    share = Decimal(sum(1 for a, b in zip(got, want) if a == b)) / len(want)
                else:
                    share = Decimal(1) if list(got) == want else Decimal(0)
        elif q.kind == e.MATCH:
            got = r.get("pairs")
            if isinstance(got, dict) and got:
                want = k["pairs"]
                right = sum(1 for left, b in want.items() if got.get(left) == b)
                if k.get("partial"):
                    share = Decimal(right) / len(want)
                else:
                    share = Decimal(1) if right == len(want) else Decimal(0)
    except Rejected:
        share = Decimal(0)
    if share is None:
        return {"answered": False, "correct": False, "points": Decimal(0), "needs_marking": False}
    return {"answered": True, "correct": share == 1, "points": (worth * share).quantize(Decimal("0.01")),
            "needs_marking": False}


def shown(q: e.Question, *, seed: Any = None) -> dict[str, Any]:
    """The question as the person answering sees it: no key, no explanation; order items and match sides mixed."""
    options = [dict(o) for o in q.options]
    if q.kind in (e.ORDER, e.MATCH) and seed is not None:
        random.Random(f"{seed}:{q.id}").shuffle(options)
    return {"id": q.id, "kind": q.kind, "prompt": q.prompt, "options": options, "points": q.points,
            "media": q.media}


def draw(found: list[e.Question], count: int, *, seed: Any = None, spread: bool = True) -> list[e.Question]:
    """Pick up to ``count`` questions at random; with ``spread``, take from each difficulty in turn, so a draw is
    not all easy or all hard."""
    pick = random.Random(seed) if seed is not None else random.SystemRandom()
    found = sorted(found, key=lambda q: str(q.id))
    if not spread:
        pick.shuffle(found)
        return found[:count]
    buckets: dict[int, list[e.Question]] = {}
    for q in found:
        buckets.setdefault(q.difficulty, []).append(q)
    for b in buckets.values():
        pick.shuffle(b)
    out: list[e.Question] = []
    levels = sorted(buckets)
    while len(out) < count and any(buckets.values()):
        for d in levels:
            if buckets[d] and len(out) < count:
                out.append(buckets[d].pop())
    pick.shuffle(out)
    return out
