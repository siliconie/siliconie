"""English texts for ratings' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_rating_kind": _("Those things cannot be rated."),
    "no_such_subject": _("There is no such thing to rate here."),
    "no_such_rating": _("There is no such rating here."),
    "may_not_rate": _("You cannot rate this."),
    "reply_to_own": _("Nobody replies to their own rating."),
}

FIELD_MESSAGES = {
    "invalid_stars": _("Give from 1 to 5 stars."),
    "invalid_rating_criteria": _("Give at most ten named criteria, each from 1 to 5."),
    "rating_text_too_long": _("That is too long."),
}
