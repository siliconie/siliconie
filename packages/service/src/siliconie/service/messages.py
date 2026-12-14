"""What service's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "invalid_api_key": _("This API key is not valid."),
    "service_account_not_found": _("There is no such service account here."),
    "service_key_not_found": _("There is no such API key here."),
}

FIELD_MESSAGES = {
    "disabled": _("This service account is disabled."),
}
