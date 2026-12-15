"""English texts for pricing's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "rate_not_found": _("There is no such rate here."),
}

FIELD_MESSAGES = {
    "invalid_service": _("Name the service with lower-case words joined by dots, such as logistics.delivery."),
    "invalid_surcharge": _("A surcharge has a label and either an amount or a percent."),
}
