"""English texts for promotions' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_promotion": _("There is no such promotion here."),
    "promotion_ended": _("This promotion has ended."),
    "promotion_used": _("This promotion was used already. End it instead of deleting it."),
    "promotion_code_taken": _("This place has a promotion with that code already."),
    "promotion_code_unknown": _("There is no such code here."),
    "promotion_code_not_started": _("This code cannot be used yet."),
    "promotion_code_ended": _("This code has ended."),
    "promotion_code_used_up": _("This code has been used as many times as it can be."),
    "promotion_code_used": _("You have used this code as many times as you can."),
    "promotion_code_not_here": _("This code is not for what you are paying in."),
    "promotion_code_not_for_these": _("This code is not for anything in your cart."),
    "promotion_code_minimum": _("What this code is for does not come to its minimum yet."),
}

FIELD_MESSAGES = {
    "invalid_promotion_code": _("Use 3 to 24 letters, digits and dashes."),
    "invalid_percent": _("A percentage must be above 0 and at most 100."),
    "promotion_ends_before_start": _("End it after it starts."),
}
