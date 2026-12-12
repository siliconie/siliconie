"""What engagement's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "target_type_unknown": _("Nothing here can be engaged with this way."),
    "target_not_found": _("There is no such thing here, or you may not see it."),
    "react_not_allowed": _("Reactions are off here."),
    "rate_not_allowed": _("Ratings are off here."),
    "share_not_allowed": _("This cannot be shared."),
    "bookmark_not_allowed": _("This cannot be bookmarked."),
    "follow_not_allowed": _("This cannot be followed."),
    "report_not_allowed": _("This cannot be reported."),
    "mention_not_allowed": _("Mentions are off here."),
    "stickers_not_allowed": _("Sticker reactions are off here."),
    "reaction_not_available": _("This reaction is not available here."),
    "reaction_final": _("Your reaction here cannot be changed."),
    "reaction_limit": _("You have reacted here as many times as you may."),
    "rating_not_found": _("You have not rated this."),
    "bookmark_not_found": _("You have not bookmarked this."),
    "follow_not_found": _("You do not follow this."),
    "already_reported": _("You already reported this, and your report is still open."),
    "report_not_found": _("There is no such report."),
    "report_closed": _("This report is closed."),
    "report_unchanged": _("The report already has this status."),
    "not_a_moderator": _("Only this target's moderators may do this."),
    "pack_not_found": _("There is no such sticker pack here."),
    "pack_code_taken": _("Another sticker pack here has this code."),
    "pack_full": _("This pack has as many stickers as it may."),
    "sticker_not_found": _("There is no such sticker."),
    "sticker_exists": _("This picture is already in the pack."),
}

FIELD_MESSAGES = {
    "invalid": _("This value is not valid."),
    "required": _("This is required."),
    "too_long": _("This is too long."),
    "too_many": _("There are too many of these."),
    "out_of_range": _("This number is out of range."),
    "reviews_off": _("Written reviews are off here."),
    "not_found": _("There is no such thing here, or you may not see it."),
    "not_ready": _("The file has not finished uploading."),
    "not_an_image": _("A sticker must be a picture."),
    "too_large": _("The file is larger than allowed here."),
}
