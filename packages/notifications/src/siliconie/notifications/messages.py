"""What notifications' codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "notification_not_found": _("There is no such notification."),
    "provider_not_found": _("No installed provider of that name sends that channel."),
}

FIELD_MESSAGES = {
    "invalid_link": _("A link is a path in the app, such as /forms, or an address that starts with https://."),
    "not_member": _("Everyone it goes to must be a member of this place."),
    "place_not_found": _("There is no such place."),
    "unusable_address": _("Some of what was typed is not an email address or a phone number: count it again to see which."),
    "not_for_typed_addresses": _("A broadcast to addresses typed by hand goes now: it cannot be put off."),
    "audience_changed": _("The number of people it goes to has changed since it was counted: count it again."),
    "no_address": _("You have no address this way: prove an address, or open the app on a phone first."),
    "not_set_up": _("This provider is not set up here yet: give it its credentials first."),
}
