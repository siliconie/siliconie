"""English texts for customs' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "declaration_not_found": _("There is no such declaration."),
    "declaration_locked": _("This declaration can no longer change that way."),
    "tariff_rate_missing": _("The tariff has no rate for one of these HS codes."),
}

FIELD_MESSAGES = {
    "invalid_hs_code": _("Give an HS code of 4 to 10 digits, such as 0901.11."),
    "invalid_rate": _("Give a rate as a percentage from 0 to 1000."),
    "invalid_customs_direction": _("Choose import or export."),
    "invalid_country": _("Give a two-letter country code, such as TZ."),
}
