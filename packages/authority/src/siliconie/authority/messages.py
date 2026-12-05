"""What authority's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "role_not_found": _("There is no such role."),
    "assignment_not_found": _("There is no such role assignment."),
    "record_not_found": _("There is no such record."),
    "already_owner": _("This person already owns it."),
    "invalid_change": _("This change is not possible from the current status."),
}

FIELD_MESSAGES = {
    "before_start": _("The end must come after the start."),
    "suggested_permission": _("A suggested permission cannot be removed; it comes with the package."),
    "unknown_permission": _("There is no such permission."),
}
