"""English texts for cases' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "contact_form_off": _("This place does not take messages through its contact form."),
    "no_such_case": _("There is no such case here."),
    "case_closed": _("The case is closed. Open it again to change it."),
    "case_cannot_move": _("A case cannot move to that status from where it is."),
    "case_not_resolved": _("Only a resolved case can be said to be solved or not."),
    "cases_not_taken": _("This place does not take cases from its members."),
}

FIELD_MESSAGES = {
    "invalid_case_priority": _("Choose low, medium, high or urgent."),
    "invalid_case_status": _("Choose new, open, pending, resolved or closed."),
    "case_not_a_member": _("Only a member of this place can handle a case."),
    "invalid_contact_email": _("Give an email address we can answer on."),
    "contact_way_needed": _("Give an email address or a phone number, so we can answer."),
}
