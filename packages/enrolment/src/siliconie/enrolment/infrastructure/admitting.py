"""Where admissions is installed: an admitted applicant becomes a student, with their guardian, enrolled in the
intake's programme at its stage."""
from __future__ import annotations

from typing import Any

from siliconie.admissions.interface import api as admissions
from siliconie.kernel import Context, on

from ..application import enrolling, students
from ..application.ports import store


@on("admissions.admitted")
def admitted(ctx: Context, event: Any) -> None:
    if store().students.from_application(event.application) is not None:
        return
    a = admissions.application(event.application)
    if a is None:
        return
    s = students.create(ctx, {"name": a["name"], "date_of_birth": a["date_of_birth"], "sex": a["sex"],
                              "email": a["email"] if a["person"] else "", "phone": a["phone"] if a["person"] else "",
                              "person": a["person"]}, application=a["id"])
    if a["guardian_name"] or not a["person"]:
        students.add_guardian(ctx, s.id, {
            "name": a["guardian_name"] or "Guardian", "relation": a["guardian_relation"],
            "phone": a["guardian_phone"] or ("" if a["person"] else a["phone"]),
            "email": a["guardian_email"] or ("" if a["person"] else a["email"]),
            "person": None if a["person"] else a["applied_by"]})
    enrolling.enrol(ctx, s.id, {"programme": event.programme, "stage": event.stage, "period": event.period})


PLUGINS: list[Any] = []
LISTENERS = [admitted]
