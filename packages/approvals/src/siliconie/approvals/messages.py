"""English texts for approvals' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_approval": _("There is no such approval request here."),
    "no_such_approval_kind": _("Nothing of this kind can be approved here."),
    "no_such_approval_subject": _("What was to be approved is no longer there."),
    "approval_waiting": _("This already waits for approval."),
    "approval_given": _("This is already approved, and has not changed since."),
    "approval_finished": _("This request is already closed."),
    "approval_own_work": _("You asked for this or worked on it, so someone else must decide."),
    "approval_decided_once": _("You already gave your answer on this request."),
    "approval_not_yours": _("This step is for other people to decide."),
    "approval_needs_person": _("Only a person can decide."),
    "approval_not_asked_by_you": _("Only the person who asked can take it back."),
    "approval_subject_changed": _("This changed after approval was asked. It must be asked again."),
    "approval_flow_fixed": _("The steps for this are set further up, and cannot be changed here."),
}

FIELD_MESSAGES = {
    "invalid_approval_answer": _("Choose approve or reject."),
    "invalid_approval_step": _("Each step has a title, roles or people, and how many must agree."),
    "invalid_approval_role": _("Give roles by their codes."),
    "invalid_approval_person": _("Choose people from the list."),
    "invalid_approval_amount": _("Give an amount from 0 with at most 2 decimal places."),
    "invalid_approval_currency": _("Give the three-letter currency the amounts are in, such as TZS."),
    "approval_step_names_nobody": _("Name at least one role or person for this step."),
    "approval_needs_more_people": _("More must agree than there are people named."),
    "approval_person_not_member": _("Everyone named must be a member of the place."),
}
