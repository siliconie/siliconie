"""What AzamPay's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "azampay_not_set_up": _("AzamPay is not set up here yet."),
    "azampay_unavailable": _("AzamPay did not answer. Try again in a moment."),
    "azampay_lookup_incomplete": _("Give the bank or network, and the account number."),
}
