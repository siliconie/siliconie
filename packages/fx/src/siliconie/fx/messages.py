"""English texts for fx's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_rate": _("There is no such exchange rate here."),
    "no_rate": _("There is no exchange rate between these currencies yet."),
}

FIELD_MESSAGES = {
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_exchange_rate": _("Give a rate above zero."),
    "invalid_fx_amount": _("Give an amount to convert."),
    "same_currency": _("Choose two different currencies."),
}
