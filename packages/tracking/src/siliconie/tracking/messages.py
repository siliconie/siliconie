"""English texts for tracking's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "tracking_subject_unknown": _("That cannot be tracked here."),
    "tracking_subject_not_found": _("There is no such thing to follow."),
    "tracking_not_live": _("It is not on its way, so its position is not taken now."),
}

FIELD_MESSAGES = {
    "invalid_milestone_code": _("Use lower-case letters, digits and underscores, starting with a letter."),
}
