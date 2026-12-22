"""English texts for positions' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_job": _("There is no such job here."),
    "no_such_position": _("There is no such position here."),
    "no_such_path": _("There is no such career path here."),
    "no_such_successor": _("That person is not named as a successor here."),
    "job_archived": _("That job is archived."),
    "reporting_loop": _("A position cannot report, at any distance, to itself."),
}

FIELD_MESSAGES = {
    "invalid_pay": _("Give an amount of zero or more, with at most two decimals."),
    "pay_range_upside_down": _("The most is below the least."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_role_code": _("A role code is lower-case letters, numbers and underscores."),
    "invalid_position_status": _("Choose open, frozen or closed."),
    "invalid_readiness": _("Choose now, 1_2_years or 3_years."),
    "unit_not_inside": _("Choose this place or a department inside it."),
    "path_to_itself": _("A position does not lead to itself."),
    "successor_not_a_member": _("Only a member of this place can be named."),
    "no_such_job": _("There is no such job here."),
    "no_such_position": _("There is no such position here."),
}
