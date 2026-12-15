"""English texts for roster's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "crew_not_found": _("There is no such crew member here."),
    "crew_not_a_member": _("Only members of the place can be on its crew."),
    "crew_already": _("They are on the crew already."),
    "shift_not_found": _("There is no such shift here."),
    "shift_overlaps": _("They already have a shift then."),
    "crew_not_active": _("They are not on the active crew."),
}

FIELD_MESSAGES = {
    "invalid_skill": _("Use lower-case letters, digits, dots and underscores, starting with a letter."),
    "ends_before_start": _("A shift ends after it starts."),
    "shift_too_long": _("A shift lasts at most 24 hours."),
}
