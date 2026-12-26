"""English texts for defects' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_defect": _("There is no such defect here."),
    "no_such_liability_period": _("There is no such liability period here."),
    "liability_period_exists": _("That already has a liability period; change it instead."),
    "not_your_place_to_raise": _("Only members of this place raise defects here."),
    "defect_fixed": _("That defect is fixed and waiting to be checked."),
    "defect_closed": _("That defect is closed."),
    "defect_withdrawn": _("That defect is withdrawn."),
    "defect_not_fixed": _("That defect isn't fixed yet."),
    "check_someone_elses_fix": _("Someone other than whoever fixed it checks the fix."),
}

FIELD_MESSAGES = {
    "invalid_defect_priority": _("Choose low, medium, high or urgent."),
    "invalid_photos": _("Give at most 20 photos, as file ids."),
    "invalid_months": _("Choose from 1 to 120 months."),
    "invalid_about": _("Say the kind and id of what this is about."),
    "due_before_today": _("Choose a due day from today on."),
    "not_in_this_place": _("They aren't a member of this place."),
}
