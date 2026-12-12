"""What thread's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "thread_not_found": _("There is no such conversation, or you are not in it."),
    "message_not_found": _("There is no such message."),
    "attachment_not_found": _("There is no such attachment."),
    "participant_not_found": _("This person is not in the conversation."),
    "subject_type_unknown": _("Nothing here can be talked about this way."),
    "place_not_found": _("There is no such place."),
    "no_platform": _("The platform is not set up yet."),
    "thread_archived": _("This conversation is closed."),
    "broadcast_only": _("Only the group's admins post here."),
    "not_an_admin": _("Only the group's admins may do this."),
    "not_a_moderator": _("Only its moderators may do this."),
    "not_your_message": _("This is not your message."),
    "message_deleted": _("This message was deleted."),
    "forwarded_unchanged": _("A forwarded message cannot be changed."),
    "last_admin": _("A group needs an admin: make someone else admin first."),
    "cannot_pin": _("This message cannot be pinned."),
    "cannot_forward": _("This message cannot be forwarded."),
    "other_place": _("Messages are forwarded only to conversations in the same place."),
}

FIELD_MESSAGES = {
    "invalid": _("This value is not valid."),
    "required": _("This is required."),
    "too_long": _("This is too long."),
    "too_many": _("There are too many of these."),
    "too_short": _("This is too short."),
    "not_found": _("There is no such thing here, or you may not see it."),
    "not_ready": _("The file has not finished uploading."),
    "yourself": _("This cannot be you."),
    "not_a_member": _("Everyone must belong to the place."),
    "wrong_kind": _("The file is not of this kind."),
    "duration_required": _("Say how long the voice note is."),
    "already_sent": _("This file was sent already."),
    "alone": _("A sticker is sent on its own."),
}
