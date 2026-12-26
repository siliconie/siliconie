"""English texts for immunisations' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_vaccine": _("There is no such vaccine here."),
    "no_such_patient": _("There is no such patient here."),
    "no_such_dose": _("There is no such dose here."),
    "vaccine_code_taken": _("Another vaccine here already has that code."),
    "date_of_birth_needed": _("Add the patient's date of birth first: the schedule counts from it."),
    "vaccine_not_in_use": _("That vaccine is no longer in use here."),
    "every_dose_given": _("Every dose of that vaccine has been given."),
    "too_soon_after_last_dose": _("Doses of one vaccine must be at least four weeks apart."),
    "dose_voided": _("That dose was already voided."),
    "later_dose_given": _("A later dose of that vaccine was given: void that one first."),
}

FIELD_MESSAGES = {
    "invalid_vaccine_code": _("Give a short code of letters and numbers, such as BCG or PENTA."),
    "invalid_dose_weeks": _("Give each dose's age in weeks, in order, such as 6, 10, 14."),
    "not_a_likely_date": _("That date can't be right: check it was typed correctly."),
    "invalid_site": _("Choose left arm, right arm, left thigh, right thigh, oral or other."),
    "invalid_immunisation_period": _("Give a period of at most a year, the first day before the last."),
}
