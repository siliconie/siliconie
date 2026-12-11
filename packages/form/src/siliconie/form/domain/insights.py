"""Statistics over a form's answers. Pure Python: everything takes questions and answers and returns plain dicts.

* ``summarise``: headline numbers, a zero-filled trend, busiest weekday and hour, completion, and a breakdown for
  every question that fits its type (counts and shares for choices, yes/no and ratings; min, max, mean, median,
  quartiles and a histogram for numbers and ratings; earliest, latest and by month for dates; top values and terms
  for text).
* ``crosstab``: how two choice questions relate. ``breakdown``: a number or a rating grouped by a choice question.
* ``export_table``: a header and rows with choice ids replaced by their labels, ready for a spreadsheet.

Times are grouped in the viewer's local time (``tz_offset_minutes``: Tanzania is 180). Percentages are 0-100 rounded
to one decimal, means to two. A choice no longer on a question is reported under ``_other`` so nothing disappears.
Yes and no are reported as the ids ``yes`` and ``no``; clients word them.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from decimal import Decimal
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .entities import Response
from .errors import Rejected
from .questions import CHOICE_TYPES, Question

BUCKETS = ("day", "week", "month")
GROUP_TYPES = CHOICE_TYPES + ("yes_no",)
OTHER = "_other"
MAX_TREND_POINTS = 400
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

_STOPWORDS = frozenset(
    """a an and are as at be but by for from has have i in is it its of on or our
    so that the their them they this to was we were will with you your not no yes
    na ya wa kwa ni la za katika hii huu hizi hao yake yao kuwa sana pia lakini
    au ili kama kwamba cha vya wake wangu yangu""".split()
)
_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)


def _pct(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def _round(x: float) -> float:
    return round(float(x), 2)


def _local(dt: datetime, tz_offset_minutes: int) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (dt.astimezone(timezone.utc) + timedelta(minutes=tz_offset_minutes)).replace(tzinfo=None)


def bucket_start(d: date, bucket: str) -> date:
    if bucket == "week":
        return d - timedelta(days=d.weekday())
    if bucket == "month":
        return d.replace(day=1)
    return d


def _next_bucket(d: date, bucket: str) -> date:
    if bucket == "week":
        return d + timedelta(days=7)
    if bucket == "month":
        return date(d.year + (d.month == 12), (d.month % 12) + 1, 1)
    return d + timedelta(days=1)


def choose_bucket(first: datetime | None, last: datetime | None) -> str:
    """Days up to a month, weeks up to about seven months, months beyond."""
    if first is None or last is None:
        return "day"
    span = (last - first).days
    return "day" if span <= 31 else "week" if span <= 210 else "month"


def choice_options(q: Question) -> list[dict[str, str]]:
    if q.type == "yes_no":
        return [{"id": "yes", "label": ""}, {"id": "no", "label": ""}]
    return [{"id": str(c["id"]), "label": str(c.get("label", c["id"]))} for c in q.config.get("choices", []) or []]


def _selected(value: Any) -> list[str]:
    if isinstance(value, bool):
        return ["yes" if value else "no"]
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return [str(value)]


# One question ---------------------------------------------------------------------------------------------------

def _choice_stats(q: Question, values: list[Any]) -> dict[str, Any]:
    options = choice_options(q)
    counts: Counter = Counter()
    picks = 0
    for v in values:
        for cid in set(_selected(v)):
            counts[cid] += 1
            picks += 1
    known = {o["id"] for o in options}
    answered = len(values)
    rows = [{"id": o["id"], "label": o["label"], "count": counts.get(o["id"], 0),
             "percent": _pct(counts.get(o["id"], 0), answered)} for o in options]
    unlisted = sum(n for cid, n in counts.items() if cid not in known)
    if unlisted:
        rows.append({"id": OTHER, "label": "", "count": unlisted, "percent": _pct(unlisted, answered)})
    top = max(rows, key=lambda r: r["count"]) if rows and answered else None
    out: dict[str, Any] = {"options": rows,
                           "top": {"id": top["id"], "label": top["label"], "count": top["count"]}
                           if top and top["count"] else None}
    if q.type == "multiple_choice":
        out["average_selected"] = _round(picks / answered) if answered else 0.0
    return out


def _histogram(values: list[float], bins: int = 10) -> list[dict[str, Any]]:
    lo, hi = min(values), max(values)
    if lo == hi:
        return [{"from": lo, "to": hi, "count": len(values)}]
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        counts[min(int((v - lo) / width), bins - 1)] += 1
    return [{"from": _round(lo + i * width), "to": _round(lo + (i + 1) * width), "count": counts[i]}
            for i in range(bins)]


def number_summary(values: Sequence[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "sum": 0, "mean": None, "median": None, "min": None, "max": None, "stdev": None,
                "q1": None, "q3": None}
    q1 = q3 = None
    if len(values) >= 2:
        q = statistics.quantiles(values, n=4, method="inclusive")
        q1, q3 = _round(q[0]), _round(q[2])
    return {"count": len(values), "sum": _round(sum(values)), "mean": _round(statistics.fmean(values)),
            "median": _round(statistics.median(values)), "min": _round(min(values)), "max": _round(max(values)),
            "stdev": _round(statistics.stdev(values)) if len(values) > 1 else 0.0, "q1": q1, "q3": q3}


def _number_stats(values: list[Any]) -> dict[str, Any]:
    nums = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return {**number_summary(nums), "histogram": _histogram(nums) if nums else []}


def _date_stats(values: list[Any]) -> dict[str, Any]:
    days: list[date] = []
    for v in values:
        try:
            days.append(date.fromisoformat(str(v)))
        except ValueError:
            continue
    by_month = Counter(d.strftime("%Y-%m") for d in days)
    by_weekday = Counter(d.weekday() for d in days)
    return {"earliest": min(days).isoformat() if days else None, "latest": max(days).isoformat() if days else None,
            "by_month": [{"month": k, "count": by_month[k]} for k in sorted(by_month)],
            "by_weekday": [{"weekday": WEEKDAYS[i], "count": by_weekday.get(i, 0)} for i in range(7)]}


def _text_stats(q: Question, values: list[Any]) -> dict[str, Any]:
    texts = [str(v).strip() for v in values if isinstance(v, str) and v.strip()]
    out: dict[str, Any] = {"average_length": _round(statistics.fmean(len(t) for t in texts)) if texts else 0.0,
                           "unique": len({t.casefold() for t in texts})}
    if q.type != "long_text":
        first: dict[str, str] = {}
        counts: Counter = Counter()
        for t in texts:
            first.setdefault(t.casefold(), t)
            counts[t.casefold()] += 1
        out["top_values"] = [{"value": first[k], "count": n} for k, n in counts.most_common(10)]
    else:
        words: Counter = Counter()
        for t in texts:
            words.update(w for w in (m.casefold() for m in _WORD.findall(t)) if w not in _STOPWORDS)
        out["average_words"] = _round(statistics.fmean(len(t.split()) for t in texts)) if texts else 0.0
        out["top_terms"] = [{"term": k, "count": n} for k, n in words.most_common(15)]
    return out


def _pay_stats(values: list[Any]) -> dict[str, Any]:
    """How many paid, are waiting or failed, and how much was paid."""
    states = Counter(v.get("status") for v in values if isinstance(v, dict))
    paid = [Decimal(str(v["amount"])) for v in values if isinstance(v, dict) and v.get("status") == "paid"]
    currency = next((v.get("currency") for v in values if isinstance(v, dict)), "")
    return {"paid": states.get("paid", 0), "waiting": states.get("waiting", 0), "failed": states.get("failed", 0),
            "total_paid": str(sum(paid, Decimal(0))), "currency": currency}


def _question_stats(q: Question, values: list[Any], total: int) -> dict[str, Any]:
    out: dict[str, Any] = {"id": q.id, "label": q.label, "type": q.type, "required": q.required,
                           "answered": len(values), "skipped": total - len(values),
                           "response_rate": _pct(len(values), total)}
    if q.type in GROUP_TYPES:
        out.update(_choice_stats(q, values))
    elif q.type in ("number", "rating"):
        out.update(_number_stats(values))
    elif q.type == "date":
        out.update(_date_stats(values))
    elif q.type == "file":
        out["files"] = sum(len(v) for v in values if isinstance(v, list))
    elif q.type == "pay":
        out.update(_pay_stats(values))
    else:
        out.update(_text_stats(q, values))
    return out


# The whole form -------------------------------------------------------------------------------------------------

def _trend(times: list[datetime], bucket: str) -> list[dict[str, Any]]:
    if not times:
        return []
    counts = Counter(bucket_start(t.date(), bucket) for t in times)
    cur, last = min(counts), max(counts)
    points: list[dict[str, Any]] = []
    while cur <= last and len(points) < MAX_TREND_POINTS:
        points.append({"period": cur.isoformat(), "count": counts.get(cur, 0)})
        cur = _next_bucket(cur, bucket)
    return points


def summarise(questions: Sequence[Question], responses: Iterable[Response], *, bucket: str = "",
              tz_offset_minutes: int = 0) -> dict[str, Any]:
    rows = list(responses)
    total = len(rows)
    times = [_local(r.submitted_at, tz_offset_minutes) for r in rows if r.submitted_at]
    first, last = (min(times), max(times)) if times else (None, None)
    bucket = bucket if bucket in BUCKETS else choose_bucket(first, last)

    respondents = Counter(str(r.respondent_id) for r in rows if r.respondent_id)
    signed_in = sum(respondents.values())
    ids = [q.id for q in questions]
    answered = [sum(1 for i in ids if i in r.answers) for r in rows]
    full = sum(1 for c in answered if c == len(ids)) if ids else 0
    weekday = Counter(t.weekday() for t in times)
    hour = Counter(t.hour for t in times)
    by_weekday = [{"weekday": WEEKDAYS[i], "count": weekday.get(i, 0)} for i in range(7)]
    by_hour = [{"hour": h, "count": hour.get(h, 0)} for h in range(24)]
    return {
        "bucket": bucket,
        "tz_offset_minutes": tz_offset_minutes,
        "summary": {
            "total": total,
            "signed_in": signed_in,
            "anonymous": total - signed_in,
            "unique_respondents": len(respondents),
            "repeat_respondents": sum(1 for n in respondents.values() if n > 1),
            "first_at": first.isoformat() if first else None,
            "last_at": last.isoformat() if last else None,
            "average_answered": _round(statistics.fmean(answered)) if answered else 0.0,
            "completion_rate": _pct(sum(answered), total * len(ids)) if total and ids else 0.0,
            "fully_completed": full,
            "fully_completed_rate": _pct(full, total),
        },
        "trend": _trend(times, bucket),
        "by_weekday": by_weekday,
        "by_hour": by_hour,
        "peak": {"weekday": max(by_weekday, key=lambda r: r["count"])["weekday"] if times else None,
                 "hour": max(by_hour, key=lambda r: r["count"])["hour"] if times else None},
        "questions": [_question_stats(q, [r.answers[q.id] for r in rows if q.id in r.answers], total)
                      for q in questions],
    }


# Two questions together -----------------------------------------------------------------------------------------

def _need(questions: Sequence[Question], qid: str, types: tuple[str, ...], field: str) -> Question:
    found = next((q for q in questions if q.id == qid), None)
    if found is None:
        raise Rejected(field, "not_a_question")
    if found.type not in types:
        raise Rejected(field, "question_type_unsuitable")
    return found


def crosstab(questions: Sequence[Question], responses: Iterable[Response], rows_by: str,
             columns_by: str) -> dict[str, Any]:
    """Answers counted by (row option, column option), among answers to both questions. A multiple-choice answer
    counts once under every option picked."""
    rq = _need(questions, rows_by, GROUP_TYPES, "rows")
    cq = _need(questions, columns_by, GROUP_TYPES, "columns")
    row_known = {o["id"] for o in choice_options(rq)}
    col_known = {o["id"] for o in choice_options(cq)}
    cells: Counter = Counter()
    considered, other_r, other_c = 0, False, False
    for r in responses:
        if rq.id not in r.answers or cq.id not in r.answers:
            continue
        considered += 1
        for rid in set(_selected(r.answers[rq.id])):
            rb = rid if rid in row_known else OTHER
            other_r |= rb == OTHER
            for cid in set(_selected(r.answers[cq.id])):
                cb = cid if cid in col_known else OTHER
                other_c |= cb == OTHER
                cells[(rb, cb)] += 1
    row_options = choice_options(rq) + ([{"id": OTHER, "label": ""}] if other_r else [])
    col_options = choice_options(cq) + ([{"id": OTHER, "label": ""}] if other_c else [])
    matrix = []
    for ro in row_options:
        counts = [cells.get((ro["id"], co["id"]), 0) for co in col_options]
        total = sum(counts)
        matrix.append({"id": ro["id"], "label": ro["label"], "counts": counts, "total": total,
                       "percents": [_pct(c, total) for c in counts]})
    return {"rows_by": {"id": rq.id, "label": rq.label, "type": rq.type},
            "columns_by": {"id": cq.id, "label": cq.label, "type": cq.type},
            "columns": col_options, "rows": matrix, "considered": considered}


def breakdown(questions: Sequence[Question], responses: Iterable[Response], group_by: str,
              measure: str) -> dict[str, Any]:
    """A number or rating summarised for each option of a choice question, such as the average rating per branch."""
    gq = _need(questions, group_by, GROUP_TYPES, "group_by")
    mq = _need(questions, measure, ("number", "rating"), "measure")
    known = {o["id"] for o in choice_options(gq)}
    groups: dict[str, list[float]] = {}
    everything: list[float] = []
    for r in responses:
        v = r.answers.get(mq.id)
        if gq.id not in r.answers or not isinstance(v, (int, float)) or isinstance(v, bool):
            continue
        everything.append(float(v))
        for cid in set(_selected(r.answers[gq.id])):
            groups.setdefault(cid if cid in known else OTHER, []).append(float(v))
    options = choice_options(gq) + ([{"id": OTHER, "label": ""}] if OTHER in groups else [])
    return {"group_by": {"id": gq.id, "label": gq.label, "type": gq.type},
            "measure": {"id": mq.id, "label": mq.label}, "overall": number_summary(everything),
            "groups": [{"id": o["id"], "label": o["label"], **number_summary(groups.get(o["id"], []))}
                       for o in options]}


# Export ---------------------------------------------------------------------------------------------------------

def _safe(value: Any) -> Any:
    """Keep a text answer from running as a formula in a spreadsheet (a cell starting = + - @ gets a quote)."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _pay_text(value: Any) -> str:
    """A payment answer as people read it, such as ``5000 TZS, paid``."""
    if not isinstance(value, dict):
        return ""
    return f"{value.get('amount', '')} {value.get('currency', '')}, {value.get('status', '')}".strip(", ")


def _cell(q: Question, value: Any, labels: Mapping[str, str]) -> Any:
    if value is None:
        return ""
    if q.type == "pay":
        return _pay_text(value)
    if q.type == "yes_no":
        return "yes" if value is True else "no"
    if q.type in CHOICE_TYPES:
        return "; ".join(_safe(labels.get(c, c)) for c in _selected(value))
    if isinstance(value, list):
        return "; ".join(str(_safe(v)) for v in value)
    return _safe(value)


def readable(q: Question, value: Any) -> str:
    """An answer as people read it: choices by their labels, yes or no, files by how many."""
    if value is None:
        return ""
    if q.type == "file":
        return str(len(value)) if isinstance(value, list) else "1"
    if q.type == "pay":
        return _pay_text(value)
    if q.type == "yes_no":
        return "yes" if value is True else "no"
    if q.type in CHOICE_TYPES:
        labels = {o["id"]: o["label"] for o in choice_options(q)}
        return "; ".join(str(labels.get(c, c)) for c in _selected(value))
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    return str(value)


def export_table(questions: Sequence[Question], responses: Iterable[Response], *,
                 tz_offset_minutes: int = 0) -> tuple[list[str], Iterator[list[Any]]]:
    """(header, rows): a row per answer, a column per question, choices by their labels. A label used twice gets
    the question's id added, so no column is ambiguous."""
    seen = Counter(q.label for q in questions)
    header = ["response", "submitted_at", "respondent", "version"] + [
        _safe(q.label) if seen[q.label] == 1 else f"{_safe(q.label)} ({q.id})" for q in questions]
    labels = {q.id: {o["id"]: o["label"] for o in choice_options(q)} for q in questions if q.type in CHOICE_TYPES}

    def rows() -> Iterator[list[Any]]:
        for r in responses:
            when = (_local(r.submitted_at, tz_offset_minutes).isoformat(sep=" ", timespec="seconds")
                    if r.submitted_at else "")
            yield [str(r.id), when, str(r.respondent_id) if r.respondent_id else "", r.version] + [
                _cell(q, r.answers.get(q.id), labels.get(q.id, {})) for q in questions]

    return header, rows()
