"""What notifications' codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "notification_not_found": _("There is no such notification."),
}

FIELD_MESSAGES = {
    "invalid_link": _("A link is a path in the app, such as /forms, or an address that starts with https://."),
    "not_member": _("Everyone it goes to must be a member of this place."),
    "place_not_found": _("There is no such place."),
}
