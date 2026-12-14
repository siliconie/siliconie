"""English texts for geo's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "geo_address_not_found": _("There is no such saved address."),
    "geo_address_book_full": _("You have saved as many addresses as you can. Remove one first."),
}

FIELD_MESSAGES = {
    "invalid_area": _("Give regions or districts, or a point and how far round it."),
}
