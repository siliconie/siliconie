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
    "not_a_root_kind": _("This kind of place cannot stand on its own; it is built inside another place."),
    "kind_not_allowed_here": _("This kind of place cannot go here."),
    "template_loop": _("This template would contain itself."),
    "template_not_alone": _("This template cannot be built on its own; it is built inside another place."),
    "template_only_alone": _("This template is built only on its own, not inside another place."),
    "template_not_here": _("This template cannot be built inside this kind of place."),
    "template_too_deep": _("This template goes too deep."),
    "template_too_big": _("This template makes too many places."),
    "requirement_unchecked": _("This template needs something nothing here can check."),
    "invitations_closed": _("This place does not take invitations."),
    "container_not_active": _("This place is not active."),
}

FIELD_MESSAGES = {
    "nowhere_to_go": _("It must be possible to build it somewhere: on its own, or inside other places."),
    "abstract": _("This kind only groups others; choose a more specific kind."),
    "unknown_kind": _("There is no such kind."),
    "unknown_template": _("There is no such template."),
    "loop": _("A kind cannot be placed under itself."),
    "code_format": _("Use 2 to 64 lowercase letters, digits or underscores, starting with a letter."),
    "slug_format": _("Use lowercase letters, digits or hyphens, starting and ending with a letter or digit."),
    "unknown_visibility": _("Choose public, protected or private."),
    "unknown_role": _("That role is not offered here."),
    "role_format": _("Give at most 20 role codes of lowercase letters, digits or underscores."),
}
