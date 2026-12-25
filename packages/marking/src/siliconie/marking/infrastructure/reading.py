"""Where ai is installed: a scanned script can be read by AI (Claude, Gemini or ChatGPT, as the place has set up).
The scan comes from storage; what AI reads is only a reading, each mark with how sure it is, and anything doubtful
goes to the review queue like any other reading."""
from __future__ import annotations

import json
import re
from typing import Any
from uuid import UUID

from django.utils.translation import gettext_lazy as _

from siliconie.ai.interface import api as ai
from siliconie.kernel import Conflict, Invalid, NotFound, plugin

from ..application.ports import Reader
from ..domain.errors import Refused

ASK = ("This is a scanned exam script. Read the candidate's exam number, the total written on the script, and the "
       "mark written beside each question. The questions are: {questions}. Answer with JSON only, in this form: "
       '{{"exam_number": "...", "exam_number_confidence": 0-100, "total": number or null, '
       '"total_confidence": 0-100, "marks": [{{"no": "1", "mark": number or null, "confidence": 0-100}}]}}. '
       "Copy the exam number exactly as written. A mark you can't read is null with confidence 0; never work a mark "
       "out from the answer, only read what the marker wrote.")


def _number(value: Any) -> Any:
    if value in (None, ""):
        return None
    try:
        return str(value).strip()
    except (TypeError, ValueError):
        return None


def _sure(value: Any) -> float:
    """The model says 0 to 100; marking counts 0 to 1."""
    try:
        return max(0.0, min(100.0, float(value))) / 100
    except (TypeError, ValueError):
        return 0.0


def understood(text: str) -> dict[str, Any]:
    """What the model answered, as a reading; anything that isn't JSON in that form reads as nothing."""
    found = re.search(r"\{.*\}", text or "", re.S)
    try:
        got = json.loads(found.group(0)) if found else {}
    except ValueError:
        got = {}
    if not isinstance(got, dict):
        got = {}
    marks = [{"no": str(m.get("no") or "").strip(), "mark": _number(m.get("mark")), "confidence": _sure(m.get("confidence"))}
             for m in got.get("marks") or [] if isinstance(m, dict)]
    return {"exam_number": str(got.get("exam_number") or "").strip()[:60] or None,
            "exam_number_confidence": _sure(got.get("exam_number_confidence")),
            "total": _number(got.get("total")), "total_confidence": _sure(got.get("total_confidence")),
            "marks": marks}


@plugin("ai", default=True)
class ByAI(Reader):
    key = "ai.read"
    label = _("Read by AI")

    def read(self, ctx: Any, exam: dict[str, Any], file: str) -> dict[str, Any]:
        try:
            from siliconie.storage.interface import api as storage
        except ImportError:
            raise Refused("script_not_readable") from None
        try:
            kind, data = storage.read(ctx, UUID(str(file)), most=5 * 1024 * 1024)
        except (ValueError, NotFound, Invalid, Conflict):
            raise Refused("script_not_readable") from None
        questions = "; ".join(f"{q['no']} (out of {q['most']})" for q in exam["questions"])
        try:
            draft = ai.ask(ctx, "read", instruction=ASK.format(questions=questions)[:2000], images=[(kind, data)],
                           subject_kind="marking.exam", subject_id=str(exam["id"]))
        except Invalid:
            raise Refused("script_not_readable") from None  # not a picture AI can read
        if draft["status"] != "ready":
            raise Refused("script_not_readable")
        return understood(draft["output"])


PLUGINS = [ByAI]
LISTENERS: list[Any] = []
