"""What PayLink's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "payment_link_not_found": _("There is no such payment link."),
    "link_payment_not_found": _("There is no such payment through this link."),
    "link_inactive": _("This payment link is paused."),
    "link_expired": _("This payment link has expired."),
    "link_used_up": _("This payment link has been used as many times as it may be."),
}

FIELD_MESSAGES = {
    "too_long": _("This is too long."),
    "invalid_amount": _("Give an amount above zero, with at most two decimals."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_amount_type": _("Choose fixed or open."),
    "not_for_open_link": _("An open link has no fixed amount: the payer chooses."),
    "below_minimum": _("This is below the least amount."),
    "above_maximum": _("This is above the most amount."),
    "fixed_amount": _("This link asks for a fixed amount."),
    "invalid_max_uses": _("Give a whole number of at least one."),
}
