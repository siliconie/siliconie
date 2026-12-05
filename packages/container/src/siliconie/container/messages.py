"""What container's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "container_not_found": _("No such container."),
    "invitation_not_found": _("There is no such invitation."),
    "join_request_not_found": _("There is no such request to join."),
    "kind_not_found": _("There is no such kind of container."),
    "member_not_found": _("This person is not a member here."),
    "template_not_found": _("There is no such template."),
    "template_child_not_found": _("That part of the template is not there."),
    "build_not_found": _("There is no such build."),
    "invalid_change": _("This change is not possible from the current status."),
    "template_archived": _("This template is archived."),
    "stale_version": _("Someone changed this meanwhile. Reload and try again."),
}

FIELD_MESSAGES = {
    "abstract": _("This kind only groups others; choose a more specific kind."),
    "unknown_kind": _("There is no such kind."),
    "unknown_template": _("There is no such template."),
    "loop": _("A kind cannot be placed under itself."),
}
