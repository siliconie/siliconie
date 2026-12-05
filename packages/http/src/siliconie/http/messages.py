"""What the HTTP transport's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "invalid_json": _("The request body is not valid JSON."),
    "json_required": _("Send the request as JSON."),
    "object_expected": _("The request body must be a JSON object."),
    "unknown_operation": _("No such operation."),
    "csrf_failed": _("Your session check failed. Reload the page and try again."),
}
