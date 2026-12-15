"""English texts for freight's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "booking_not_found": _("There is no such booking."),
    "booking_closed": _("This booking can no longer change that way."),
}

FIELD_MESSAGES = {
    "not_a_freight_departure": _("This departure does not carry freight."),
    "invalid_cargo": _("Give the cargo's weight in kg, its volume in m3 or its pieces, as numbers above zero."),
}
