"""For other packages, such as enrolment, which takes in admitted applicants:

    from siliconie.admissions.interface import api as admissions

    admissions.application(id)   # the applicant's details, or none
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store


def application(key: UUID) -> dict[str, Any] | None:
    a = store().applications.get(UUID(str(key)))
    if a is None:
        return None
    return {"id": a.id, "container": a.container_id, "intake": a.intake_id, "number": a.number, "name": a.name,
            "person": a.person_id, "applied_by": a.applied_by, "date_of_birth": a.date_of_birth, "sex": a.sex,
            "email": a.email, "phone": a.phone, "previous_school": a.previous_school,
            "guardian_name": a.guardian_name, "guardian_relation": a.guardian_relation,
            "guardian_phone": a.guardian_phone, "guardian_email": a.guardian_email, "status": a.status}
