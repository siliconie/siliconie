"""A form's questions, and the answers people give them. Pure Python.

A draft is two lists, in reading order:

    sections:  [{"id": "s1", "title": "About you", "description": ""}]
    questions: [{"id": "q1", "section": "s1", "type": "single_choice", "label": "Region", "required": true,
                 "help": "", "config": {"choices": [{"id": "c1", "label": "Arusha"}]},
                 "show_if": {"question": "<an earlier question's id>", "in": ["c2"]}}]

Ids are chosen by the editor (short and stable), so answers from every version line up. ``clean_draft`` checks a
draft as a whole and names every question that is wrong (``questions.q1: choices_required``); ``check_answers``
checks one person's answers against a published version.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from .errors import Rejected

TYPES = ("short_text", "long_text", "email", "phone", "number", "date", "single_choice", "multiple_choice", "rating",
         "yes_no", "file", "pay")
CHOICE_TYPES = ("single_choice", "multiple_choice")
TEXT_TYPES = ("short_text", "long_text", "email", "phone")
CONDITION_TYPES = ("single_choice", "multiple_choice", "yes_no")  # what show_if may look at

MAX_QUESTIONS = 300
MAX_SECTIONS = 50
MAX_CHOICES = 200
MAX_LABEL = 500
MAX_HELP = 2000
TEXT_LIMIT = {"short_text": 500, "long_text": 10_000, "email": 254, "phone": 20}
ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE = re.compile(r"^\+?[0-9]{7,15}$")
MAX_FILES = 10
MAX_FILE_TYPES = 20
MAX_FILE_MB = 5120
FILE_TYPE = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]{0,63}/([a-z0-9][a-z0-9!#$&^_.+-]{0,126}|\*)$")
PAY = "pay"
MOBILE_MONEY, CARD, PAY_FOR_ME = "mobile_money", "card", "pay_for_me"
PAY_METHODS = (MOBILE_MONEY, CARD, PAY_FOR_ME)  # pay_for_me: others pay, through a Pay For Me request
CURRENCY = re.compile(r"^[A-Z]{3}$")
MAX_AMOUNT = Decimal("1000000000")
PAYER_FIELDS = ("name", "email", "phone", "address", "city", "region", "postcode", "country")
FILE_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


@dataclass(frozen=True)
class Question:
    id: str
    type: str
    label: str
    required: bool = False
    help: str = ""
    config: Mapping[str, Any] = field(default_factory=dict)
    show_if: Mapping[str, Any] | None = None
    section: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "section": self.section, "type": self.type, "label": self.label,
                "required": self.required, "help": self.help, "config": dict(self.config),
                "show_if": dict(self.show_if) if self.show_if else None}

    @staticmethod
    def from_dict(d: Mapping[str, Any]) -> "Question":
        return Question(id=str(d["id"]), type=d["type"], label=d.get("label") or "", required=bool(d.get("required")),
                        help=d.get("help") or "", config=dict(d.get("config") or {}), show_if=d.get("show_if"),
                        section=d.get("section"))


def questions_of(rows: Sequence[Mapping[str, Any]]) -> list[Question]:
    return [Question.from_dict(r) for r in rows]


# Checking a draft ---------------------------------------------------------------------------------------------

class _Wrong(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _num(value: Any, *, whole: bool = False) -> float | int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (whole and int(value) != value):
        raise _Wrong("number_setting_invalid")
    return int(value) if whole else value


def _choices(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list) or not raw:
        raise _Wrong("choices_required")
    if len(raw) > MAX_CHOICES:
        raise _Wrong("too_many_choices")
    out, seen = [], set()
    for c in raw:
        c = c if isinstance(c, Mapping) else {"label": c}
        cid = str(c.get("id") or "").strip()
        label = str(c.get("label") or "").strip()[:MAX_LABEL]
        if not label:
            raise _Wrong("choice_label_required")
        if not ID.match(cid):
            raise _Wrong("choice_id_invalid")
        if cid in seen:
            raise _Wrong("choice_twice")
        seen.add(cid)
        out.append({"id": cid, "label": label})
    return out


def clean_config(qtype: str, raw: Any) -> dict[str, Any]:
    """The settings that make sense for the type; anything else is dropped."""
    raw = raw if isinstance(raw, Mapping) else {}
    if qtype in TEXT_TYPES:
        limit = _num(raw.get("max_length"), whole=True) or TEXT_LIMIT[qtype]
        if not 1 <= limit <= TEXT_LIMIT[qtype]:
            raise _Wrong("max_length_out_of_range")
        return {"max_length": limit}
    if qtype == "number":
        lo, hi = _num(raw.get("min")), _num(raw.get("max"))
        if lo is not None and hi is not None and lo > hi:
            raise _Wrong("min_above_max")
        return {"min": lo, "max": hi, "whole": bool(raw.get("whole"))}
    if qtype in CHOICE_TYPES:
        out: dict[str, Any] = {"choices": _choices(raw.get("choices"))}
        if qtype == "multiple_choice":
            lo, hi = _num(raw.get("min_picks"), whole=True), _num(raw.get("max_picks"), whole=True)
            n = len(out["choices"])
            if (lo is not None and not 0 <= lo <= n) or (hi is not None and not 1 <= hi <= n) or \
                    (lo is not None and hi is not None and lo > hi):
                raise _Wrong("picks_out_of_range")
            out.update(min_picks=lo, max_picks=hi)
        return out
    if qtype == "rating":
        scale = _num(raw.get("scale"), whole=True) or 5
        if not 3 <= scale <= 10:
            raise _Wrong("scale_out_of_range")
        return {"scale": scale}
    if qtype == "file":
        most = _num(raw.get("max_files"), whole=True) or 1
        if not 1 <= most <= MAX_FILES:
            raise _Wrong("max_files_out_of_range")
        size = _num(raw.get("max_mb"), whole=True)
        if size is not None and not 1 <= size <= MAX_FILE_MB:
            raise _Wrong("max_mb_out_of_range")
        kinds = raw.get("types") or []
        if not isinstance(kinds, list) or len(kinds) > MAX_FILE_TYPES:
            raise _Wrong("file_types_invalid")
        kinds = list(dict.fromkeys(str(k).strip().lower() for k in kinds))
        if not all(FILE_TYPE.match(k) for k in kinds):
            raise _Wrong("file_types_invalid")
        return {"max_files": most, "max_mb": size, "types": kinds}
    if qtype == PAY:
        return _pay_config(raw)
    return {}  # date, yes_no


def amount_of(value: Any) -> Decimal | None:
    """A positive amount with at most two decimals, from a string or number; None when it is not one."""
    if isinstance(value, bool) or value in (None, ""):
        return None
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    if not d.is_finite() or d <= 0 or d > MAX_AMOUNT or d.as_tuple().exponent < -2:  # type: ignore[operator]
        return None
    return d


def _pay_config(raw: Mapping[str, Any]) -> dict[str, Any]:
    """A fixed ``amount``, or an amount the payer chooses between ``min`` and ``max`` (either may be left out),
    in ``currency``, paid by the ``methods`` offered."""
    def money(key: str) -> str | None:
        if raw.get(key) in (None, ""):
            return None
        found = amount_of(raw.get(key))
        if found is None:
            raise _Wrong("pay_amount_invalid")
        return str(found)

    fixed, lo, hi = money("amount"), money("min"), money("max")
    if fixed is not None:
        lo = hi = None
    elif lo is not None and hi is not None and Decimal(lo) > Decimal(hi):
        raise _Wrong("min_above_max")
    currency = str(raw.get("currency") or "TZS").strip().upper()
    if not CURRENCY.match(currency):
        raise _Wrong("pay_currency_invalid")
    methods = raw.get("methods") or [MOBILE_MONEY]
    if not isinstance(methods, list) or not methods or any(m not in PAY_METHODS for m in methods):
        raise _Wrong("pay_methods_invalid")
    return {"amount": fixed, "min": lo, "max": hi, "currency": currency,
            "methods": [m for m in PAY_METHODS if m in methods]}


def pay_question(questions: Sequence[Question]) -> Question | None:
    """A form's pay question; a form has at most one."""
    return next((q for q in questions if q.type == PAY), None)


def file_type_allowed(config: Mapping[str, Any], content_type: str) -> bool:
    """Whether a file question takes this type: ``types`` holds types and families such as ``image/*``."""
    from fnmatch import fnmatchcase

    kinds = config.get("types") or []
    return not kinds or any(fnmatchcase(content_type, k) for k in kinds)


def files_in(questions: Sequence[Question], answers: Mapping[str, Any]) -> list[str]:
    """The ids of the files an answer gave, in question order."""
    out: list[str] = []
    for q in questions:
        v = answers.get(q.id)
        if q.type == "file" and isinstance(v, list):
            out.extend(str(x) for x in v)
    return out


def _show_if(raw: Any) -> dict[str, Any] | None:
    if raw in (None, "", {}):
        return None
    if not isinstance(raw, Mapping) or not str(raw.get("question") or "").strip() or \
            not isinstance(raw.get("in"), list) or not raw["in"]:
        raise _Wrong("show_if_invalid")
    return {"question": str(raw["question"]).strip(), "in": [v if isinstance(v, bool) else str(v) for v in raw["in"]]}


def clean_draft(sections: Any, questions: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """A draft's sections and questions as stored. Raises ``Rejected`` naming every problem found. A draft may
    have no questions yet; publishing needs at least one (``check_publishable``)."""
    wrong: dict[str, str] = {}
    if not isinstance(sections, list):
        raise Rejected("sections", "list_expected")
    if not isinstance(questions, list):
        raise Rejected("questions", "list_expected")
    if len(sections) > MAX_SECTIONS:
        raise Rejected("sections", "too_many")
    if len(questions) > MAX_QUESTIONS:
        raise Rejected("questions", "too_many")

    clean_sections, section_ids = [], set()
    for i, s in enumerate(sections):
        s = s if isinstance(s, Mapping) else {}
        sid = str(s.get("id") or "")
        key = f"sections.{sid or i}"
        if not ID.match(sid) or sid in section_ids:
            wrong[key] = "section_id_invalid"
            continue
        section_ids.add(sid)
        clean_sections.append({"id": sid, "title": str(s.get("title") or "").strip()[:MAX_LABEL],
                               "description": str(s.get("description") or "").strip()[:MAX_HELP]})

    clean_questions: list[dict[str, Any]] = []
    earlier: dict[str, dict[str, Any]] = {}
    for i, q in enumerate(questions):
        q = q if isinstance(q, Mapping) else {}
        qid = str(q.get("id") or "")
        key = f"questions.{qid or i}"
        if not ID.match(qid) or qid in earlier or qid in section_ids:
            wrong[key] = "question_id_invalid"
            continue
        try:
            qtype = q.get("type")
            if qtype not in TYPES:
                raise _Wrong("question_type_unknown")
            label = str(q.get("label") or "").strip()[:MAX_LABEL]
            if not label:
                raise _Wrong("question_label_required")
            section = q.get("section") or None
            if section is not None and section not in section_ids:
                raise _Wrong("section_unknown")
            config = clean_config(qtype, q.get("config"))
            show_if = _show_if(q.get("show_if"))
            if show_if:
                ref = earlier.get(show_if["question"])
                if ref is None:
                    raise _Wrong("show_if_not_before")
                if ref["type"] not in CONDITION_TYPES:
                    raise _Wrong("show_if_not_a_choice")
                offered = ({c["id"] for c in ref["config"].get("choices", [])} if ref["type"] in CHOICE_TYPES
                           else {True, False})
                if any(v not in offered for v in show_if["in"]):
                    raise _Wrong("show_if_value_unknown")
        except _Wrong as exc:
            wrong[key] = exc.code
            earlier[qid] = {"type": q.get("type"), "config": {}}
            continue
        row = {"id": qid, "section": section, "type": qtype, "label": label, "required": bool(q.get("required")),
               "help": str(q.get("help") or "").strip()[:MAX_HELP], "config": config, "show_if": show_if}
        earlier[qid] = row
        clean_questions.append(row)
    pays = [q["id"] for q in clean_questions if q["type"] == PAY]
    for qid in pays[1:]:
        wrong[f"questions.{qid}"] = "pay_once"
    if wrong:
        raise Rejected(fields=wrong)
    return clean_sections, clean_questions


def check_publishable(questions: Sequence[Mapping[str, Any]]) -> None:
    if not questions:
        raise Rejected("questions", "no_questions")


# Checking answers ---------------------------------------------------------------------------------------------

def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def shown(q: Question, answers: Mapping[str, Any]) -> bool:
    """Whether the question is asked, given the answers before it."""
    if not q.show_if:
        return True
    got = answers.get(q.show_if["question"])
    picked = got if isinstance(got, list) else [got]
    return any(v in q.show_if["in"] for v in picked)


def _check(q: Question, v: Any) -> tuple[Any, str | None]:
    """(the value as kept, a code saying what is wrong)."""
    c = q.config
    if q.type in TEXT_TYPES:
        if not isinstance(v, str):
            return None, "answer_text_expected"
        v = v.strip()
        if len(v) > c.get("max_length", TEXT_LIMIT[q.type]):
            return None, "answer_too_long"
        if q.type == "email" and not EMAIL.match(v):
            return None, "answer_email_expected"
        if q.type == "phone":
            v = re.sub(r"[\s\-()]", "", v)
            if not PHONE.match(v):
                return None, "answer_phone_expected"
        return v, None
    if q.type == "number":
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None, "answer_number_expected"
        if c.get("whole") and int(v) != v:
            return None, "answer_whole_number_expected"
        if c.get("min") is not None and v < c["min"]:
            return None, "answer_too_small"
        if c.get("max") is not None and v > c["max"]:
            return None, "answer_too_big"
        return v, None
    if q.type == "date":
        try:
            return date.fromisoformat(str(v)).isoformat(), None
        except ValueError:
            return None, "answer_date_expected"
    if q.type == "single_choice":
        ids = {x["id"] for x in c.get("choices", [])}
        return (v, None) if isinstance(v, str) and v in ids else (None, "answer_choice_expected")
    if q.type == "multiple_choice":
        ids = {x["id"] for x in c.get("choices", [])}
        if not isinstance(v, list) or not all(isinstance(x, str) and x in ids for x in v):
            return None, "answer_choice_expected"
        v = list(dict.fromkeys(v))
        if c.get("min_picks") is not None and len(v) < c["min_picks"]:
            return None, "answer_too_few_picks"
        if c.get("max_picks") is not None and len(v) > c["max_picks"]:
            return None, "answer_too_many_picks"
        return v, None
    if q.type == "rating":
        ok = isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= c.get("scale", 5)
        return (v, None) if ok else (None, "answer_rating_out_of_range")
    if q.type == "yes_no":
        return (v, None) if isinstance(v, bool) else (None, "answer_yes_no_expected")
    if q.type == "file":
        v = [v] if isinstance(v, str) else v
        if not isinstance(v, list) or not all(isinstance(x, str) and FILE_ID.match(x.lower()) for x in v):
            return None, "answer_files_expected"
        v = list(dict.fromkeys(x.lower() for x in v))
        if len(v) > c.get("max_files", 1):
            return None, "answer_too_many_files"
        return v, None
    if q.type == PAY:
        return _check_pay(q.config, v)
    return None, "question_type_unknown"


def _check_pay(c: Mapping[str, Any], v: Any) -> tuple[Any, str | None]:
    """A payment to make: ``{"account": phone, or for a card an email or phone, "method", "network", "amount" (when
    the payer chooses it), "payer": {name, email, …} (for a card)}``. What is kept is what to collect; the
    application keeps only the amount, the method and how the payment went."""
    if not isinstance(v, Mapping):
        return None, "answer_payment_expected"
    methods = c.get("methods") or [MOBILE_MONEY]
    method = str(v.get("method") or methods[0])
    if method not in methods:
        return None, "answer_pay_method_not_offered"
    message = " ".join(str(v.get("message") or "").split())[:500]
    account = re.sub(r"[\s\-()]", "", str(v.get("account") or "")) if method == MOBILE_MONEY else \
        str(v.get("account") or "").strip()
    if method == PAY_FOR_ME:
        account = ""
    elif method == MOBILE_MONEY and not PHONE.match(account):
        return None, "answer_phone_expected"
    elif method == CARD and not (EMAIL.match(account) or PHONE.match(re.sub(r"[\s\-()]", "", account))):
        return None, "answer_email_expected"
    if c.get("amount"):
        amount = Decimal(c["amount"])
    else:
        amount = amount_of(v.get("amount"))
        if amount is None:
            return None, "answer_amount_expected"
        if c.get("min") and amount < Decimal(c["min"]):
            return None, "answer_too_small"
        if c.get("max") and amount > Decimal(c["max"]):
            return None, "answer_too_big"
    payer = v.get("payer") or {}
    if not isinstance(payer, Mapping):
        return None, "answer_payer_invalid"
    payer = {k: str(payer[k]).strip()[:200] for k in PAYER_FIELDS if payer.get(k)}
    return {"amount": str(amount), "currency": c.get("currency") or "TZS", "method": method, "account": account,
            "network": str(v.get("network") or "").strip()[:40], "payer": payer, "message": message}, None


def check_answers(questions: Sequence[Question], answers: Any) -> dict[str, Any]:
    """The answers to keep, ``{question id: value}``. A blank answer is not kept; an answer to a question that is
    not shown is dropped; a shown required question must be answered. Raises ``Rejected`` naming every wrong
    answer (``answers.q1: answer_required``)."""
    if not isinstance(answers, Mapping):
        raise Rejected("answers", "object_expected")
    known = {q.id for q in questions}
    wrong = {f"answers.{k}": "not_a_question" for k in answers if str(k) not in known}
    kept: dict[str, Any] = {}
    for q in questions:
        if not shown(q, kept):
            continue
        v = answers.get(q.id)
        if is_blank(v):
            if q.required:
                wrong[f"answers.{q.id}"] = "answer_required"
            continue
        value, code = _check(q, v)
        if code:
            wrong[f"answers.{q.id}"] = code
        else:
            kept[q.id] = value
    if wrong:
        raise Rejected(fields=wrong)
    return kept
