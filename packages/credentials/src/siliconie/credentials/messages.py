"""English texts for credentials' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_credential": _("There is no such credential here."),
    "no_such_credential_kind": _("There is no such kind of credential here."),
    "no_such_credential_share": _("It is not shared with that place."),
    "no_such_place": _("There is no such place."),
    "no_such_person": _("There is no such person."),
    "credential_kind_kept_above": _("This kind is kept by a place above. Change it there."),
    "credential_fixed": _("Somebody else has seen or checked it, so it no longer changes. Replace or withdraw it."),
    "credential_replaced": _("It was already replaced. Replace the newer one."),
    "credential_withdrawn": _("It was withdrawn."),
    "credential_own": _("Somebody else must check this one."),
}

FIELD_MESSAGES = {
    "invalid_date": _("This is not a date."),
    "invalid_remind_days": _("Give at most 6 whole numbers of days, from 1 to 365."),
    "invalid_credential_about": _("Choose place, person or any."),
    "credential_ends_before_start": _("The last day is before the first."),
    "credential_kind_not_for_this": _("This kind is not for this holder."),
    "credential_kind_retired": _("This kind is no longer used."),
    "credential_file_unknown": _("Upload the file here first."),
    "credential_not_a_member": _("This person is not a member here."),
    "credential_kept_there": _("That place already keeps it."),
}
