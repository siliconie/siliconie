"""English texts for achievements' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_badge": _("There is no such badge here."),
    "badge_earned": _("People have earned that badge. Turn it off instead."),
    "badge_already_earned": _("They already have that badge."),
    "badge_not_earned": _("They do not have that badge."),
    "no_leaderboard": _("This place shows no leaderboard."),
}

FIELD_MESSAGES = {
    "invalid_badge_code": _("Use up to 40 letters, numbers, dashes or underscores."),
    "badge_code_taken": _("Another badge here has that code."),
    "invalid_badge_rule": _("Choose manual, xp, level, streak or count."),
    "badge_needs_a_value": _("Say how much earns it."),
    "badge_needs_a_reason": _("Say what is counted."),
}
