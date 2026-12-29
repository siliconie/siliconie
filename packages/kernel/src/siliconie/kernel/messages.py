"""What the kernel's codes mean, for people. Each package keeps a module like this and names it in its manifest,
so an error raised with only a code reaches every client as the same sentence, in the caller's language."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "job_not_found": _("There is no such job."),
}

FIELD_MESSAGES = {
    "required": _("This is required."),
    "invalid": _("This value is not valid."),
    "unknown": _("Nothing matches this value."),
    "unknown_field": _("This field is not part of this operation."),
    "too_long": _("This is too long."),
    "too_short": _("This is too short."),
    "too_many": _("There are too many of these."),
    "out_of_range": _("This number is out of range."),
    "taken": _("This is already taken."),
    "reserved": _("This is reserved and cannot be used."),
    "wrong": _("This is not right."),
    "invalid_or_expired": _("This is not valid, or it has expired. Start again."),
    "platform_only": _("Only the platform can use this."),
    "uuid_expected": _("Expected an id."),
    "text_expected": _("Expected text."),
    "boolean_expected": _("Expected yes or no."),
    "integer_expected": _("Expected a whole number."),
    "number_expected": _("Expected a number."),
    "decimal_expected": _("Expected a decimal number."),
    "date_expected": _("Expected a date."),
    "datetime_expected": _("Expected a date and time."),
    "duration_expected": _("Expected a duration."),
    "json_expected": _("Expected JSON."),
    "list_expected": _("Expected a list."),
    "object_expected": _("Expected an object."),
    "secret_name_expected": _("Use lowercase letters, digits, dots and underscores."),
    "secret_reference_expected": _("Expected the name of a secret."),
    "unknown_setting": _("There is no such setting."),
    "not_personal": _("This setting is not one people choose for themselves."),
    "email_address_expected": _("Expected an email address."),
    "sms_address_expected": _("Expected a phone number."),
    "unknown_outcome": _("Choose ok, refused or failed."),
    "unknown_status": _("There is no such status."),
}
