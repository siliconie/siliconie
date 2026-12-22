"""A person's data in hiring: where they applied, what they said, interviews and offers, everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    out = []
    for c in s.candidates.everywhere(person):
        for a in s.applications.of_candidates([c.id]):
            o = s.openings.get(a.opening_id)
            out.append({"place": str(c.container_id), "opening": o.title if o else "", "name": c.name,
                        "email": c.email, "phone": c.phone, "links": c.links, "stage": a.stage, "status": a.status,
                        "answers": a.answers, "cover_note": a.cover_note,
                        "offers": [{"pay": str(x.pay), "currency": x.currency, "start_on": str(x.start_on),
                                    "status": x.status} for x in s.offers.of_application(a.id)]})
    interviewed = []
    for c in s.candidates.everywhere(person):
        for a in s.applications.of_candidates([c.id]):
            interviewed += [{"starts_at": i.starts_at.isoformat(), "kind": i.kind, "status": i.status}
                            for i in s.interviews.of_application(a.id)]
    return {"applications": out, "interviews": interviewed}


def erase(ctx: Context, person: UUID) -> int:
    """Their details and what they wrote go; that an application was made, and how it ended, stays with the place."""
    s = store()
    done = 0
    for c in s.candidates.everywhere(person):
        c.name, c.email, c.phone, c.links, c.note, c.person_id = "Erased", "", "", [], "", None
        s.candidates.save(c)
        for a in s.applications.of_candidates([c.id]):
            a.answers = [{"question": x["question"], "answer": ""} for x in a.answers]
            a.cover_note = ""
            s.applications.save(a)
        done += 1
    return done
