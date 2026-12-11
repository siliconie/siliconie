"""What payments' codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "payment_not_found": _("There is no such payment."),
    "payments_not_set_up": _("No payment provider here takes this kind of payment yet."),
}

FIELD_MESSAGES = {
    "invalid_amount": _("Give an amount above zero, with at most two decimals."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_method": _("Choose mobile money, bank or card."),
    "invalid_account": _("This is not a phone number or account number that money can go to."),
    "invalid_network": _("This is not the name of a mobile network or bank."),
    "invalid_payment_purpose": _("A purpose is a name such as finance.invoice."),
    "too_long": _("This is too long."),
    "not_refundable": _("Only a payment that was received can be given back."),
    "refund_too_large": _("That is more than is left to give back from this payment."),
}
