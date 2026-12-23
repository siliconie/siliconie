"""English texts for rewards' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_points": _("There are no such points here."),
    "no_such_reward": _("There is no such reward here."),
    "no_such_redemption": _("There is no such redemption here."),
    "points_code_taken": _("This place already has points with that code."),
    "points_retired": _("These points are no longer given."),
    "not_enough_points": _("There are not enough points for that."),
    "points_over_most": _("That would be more points than anyone may hold."),
    "points_not_transferable": _("These points cannot be sent to someone else."),
    "reward_not_open": _("This reward is not available now."),
    "reward_limit_reached": _("You have taken this reward as many times as allowed."),
    "redemption_given": _("That reward was already handed over."),
    "redemption_cancelled": _("That reward was cancelled."),
}

FIELD_MESSAGES = {
    "invalid_points_code": _("Use 2 to 30 lower-case letters, digits or underscores, starting with a letter."),
    "invalid_points": _("Give a whole number of points."),
    "send_to_yourself": _("Choose someone other than yourself."),
    "reward_ends_before_start": _("A reward ends after it starts."),
}
