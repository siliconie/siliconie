"""English texts for sharing's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_thing_to_share": _("There is nothing like that here to share, or you may not share it."),
    "no_such_share": _("There is no such private link."),
    "no_such_share_link": _("This link does not work. Check that you have all of it."),
    "no_such_shared_part": _("That is not part of what was shared with you."),
    "sharing_ended": _("This link has ended. Ask whoever sent it for a new one."),
    "sharing_revoked": _("This link was taken back."),
    "sharing_too_many": _("This has as many working links as it may have. Take one back first."),
    "sign_in_to_open": _("Sign in to open this link."),
}

FIELD_MESSAGES = {
    "sharing_bad_type": _("Name a kind of thing, such as versions.document."),
    "sharing_bad_id": _("Give the thing's id."),
    "sharing_type_unknown": _("Things of this kind cannot be shared by a link."),
    "sharing_bad_status": _("Choose live, ended or revoked."),
    "sharing_needs_timezone": _("Give the time with its time zone."),
    "sharing_already_past": _("Choose a time that is still to come."),
    "sharing_too_long": _("Links here may not last that long."),
    "sharing_no_options": _("Things of this kind have nothing to choose."),
}
