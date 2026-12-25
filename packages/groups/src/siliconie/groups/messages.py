"""English texts for groups' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_group": _("There is no such group here."),
    "not_your_group": _("Only the group's leaders can do that."),
    "group_is_full": _("That group is full."),
    "in_the_group_already": _("They are in that group already."),
    "group_archived": _("That group is archived."),
    "group_not_open": _("That group doesn't take people who ask to join."),
    "asked_to_join_already": _("You have asked to join that group already."),
    "no_such_join_request": _("There is no such request to join."),
    "not_in_the_group": _("They aren't in that group."),
    "no_such_meeting": _("There is no such meeting here."),
}

FIELD_MESSAGES = {
    "invalid_group_joining": _("Choose open, request or closed."),
    "groups_too_deep": _("Groups go at most three deep, and never inside themselves."),
    "invalid_group_role": _("Choose leader, assistant or member."),
    "not_in_this_place": _("They aren't a member of this place."),
    "met_in_the_future": _("A meeting can't be held in the future."),
    "not_a_group_member": _("Only the group's members are marked."),
    "invalid_attendance_mark": _("Choose present, absent or excused."),
}
