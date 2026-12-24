"""What authority's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "role_not_found": _("There is no such role."),
    "assignment_not_found": _("There is no such role assignment."),
    "record_not_found": _("There is no such record."),
    "already_owner": _("This person already owns it."),
    "not_owner": _("Only an owner of this place can hand it over."),
    "beyond_your_role": _("You can only hand out what you hold yourself."),
    "invalid_change": _("This change is not possible from the current status."),
    "link_not_found": _("This relation was not given on this record."),
    "not_inside": _("Only the members of the record's place, or of a place inside it, can be given it."),
    "parent_elsewhere": _("A record can only sit under one in its own place or a place above it."),
    "crossing_not_found": _("There is no such access to a place."),
    "not_a_place": _("Access is opened to a place: a container that is its own boundary."),
    "no_crossing_role": _("Only platform staff whose role reaches into places can open access."),
}

FIELD_MESSAGES = {
    "before_start": _("The end must come after the start."),
    "suggested_permission": _("A suggested permission cannot be removed; it comes with the package."),
    "unknown_permission": _("There is no such permission."),
    "owner_by_transfer": _("A record gets a new owner by a transfer."),
    "relation_not_declared": _("Records of this kind cannot have this relation."),
    "parent_cycle": _("A record cannot sit under itself or under a record below it."),
    "too_deep": _("Records cannot sit this many levels deep."),
    "reason_too_short": _("Say why, in at least 10 characters."),
    "crossing_too_long": _("Access is opened for 1 to 240 minutes."),
    "not_signed_up": _("Nobody has an account with this. To make one, enter their email address and a name."),
    "no_platform": _("The platform has not been set up yet."),
}
