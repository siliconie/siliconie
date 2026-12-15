"""English texts for settlement's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "settlement_nothing_owed": _("You owe them nothing in this currency."),
    "payout_not_found": _("There is no such payout here."),
    "payout_not_pending": _("Only a payout still on its way can be marked."),
}

FIELD_MESSAGES = {
    "invalid_payout_method": _("Use cash, bank, mobile_money or other."),
}
