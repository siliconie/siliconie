"""English texts for wards' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_ward": _("There is no such ward here."),
    "no_such_bed": _("There is no such bed here."),
    "no_such_admission": _("There is no such admission here."),
    "no_such_visit": _("There is no such visit here."),
    "no_such_patient": _("There is no such patient here."),
    "visit_cancelled": _("That visit was cancelled."),
    "already_admitted": _("That patient is already on a ward."),
    "ward_closed": _("That ward is closed."),
    "ward_has_patients": _("That ward still has patients in its beds."),
    "bed_not_free": _("That bed isn't free."),
    "bed_occupied": _("A patient is in that bed: move or discharge them first."),
    "bed_label_taken": _("That ward already has a bed with that label."),
    "wrong_ward_for_patient": _("That ward doesn't take patients of that sex."),
    "same_bed": _("The patient is already in that bed."),
    "not_on_the_ward": _("That patient is no longer on the ward."),
    "admission_has_rounds": _("That admission has ward rounds: discharge the patient instead."),
}

FIELD_MESSAGES = {
    "invalid_ward_kind": _("Choose general, maternity, paediatric, surgical, icu, isolation or private."),
    "invalid_ward_sex": _("Choose any, female or male."),
    "invalid_nightly_charge": _("Give what a night costs, 0 or more."),
    "give_bed_labels": _("Give the beds' labels, up to 200 at a time."),
    "invalid_bed_status": _("Choose free, cleaning or closed."),
    "invalid_discharge_outcome": _("Choose home, referred, died or left."),
}
