"""English texts for visits' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_visit": _("There is no such visit here."),
    "no_such_patient": _("There is no such patient here."),
    "visit_already_open": _("That patient already has a visit going. Finish or cancel it first."),
    "visit_closed": _("That visit is closed. Add an addendum instead."),
    "visit_cancelled": _("That visit was cancelled."),
    "visit_not_called": _("Call the patient in first."),
    "visit_with_another_clinician": _("Another clinician is seeing that patient."),
    "visit_not_closed": _("Only a closed visit takes an addendum."),
    "visit_seeing": _("The patient is with a clinician; they close the visit."),
}

FIELD_MESSAGES = {
    "unknown_booking": _("This place has no such booking."),
    "patient_needed": _("Choose the patient: whoever booked has no single patient record here."),
    "booking_for_someone_else": _("That booking is for someone else."),
    "invalid_visit_kind": _("Choose outpatient, emergency, admission or follow_up."),
    "invalid_visit_priority": _("Choose emergency, urgent or standard."),
    "invalid_vitals": _("Give vital signs as numbers: temperature, pulse, systolic, diastolic, respiration, spo2, "
                        "weight, height, glucose or pain."),
    "vital_out_of_range": _("That vital sign can't be right. Check it was typed correctly."),
    "invalid_diagnosis": _("Each diagnosis needs a name."),
    "invalid_icd10": _("That isn't an ICD-10 code, such as J45 or E11.9."),
    "one_primary_diagnosis": _("Only one diagnosis can be the primary one."),
    "diagnosis_needed": _("Give at least one diagnosis before discharging."),
    "invalid_visit_outcome": _("Choose home, referred, admitted, died or left."),
}
