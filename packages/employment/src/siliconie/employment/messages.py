"""English texts for employment's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_employee": _("There is no such staff record here."),
    "no_such_employment": _("There is no such employment here."),
    "no_such_contract": _("There is no such contract here."),
    "no_such_warning": _("There is no such warning here."),
    "no_such_position": _("There is no such position here."),
    "position_not_open": _("That position is frozen or closed."),
    "position_full": _("Every seat in that position is taken."),
    "already_employed": _("That person is already employed here. Move them instead."),
    "employment_not_active": _("That employment is not active."),
    "employment_not_suspended": _("That employment is not suspended."),
    "employment_ended": _("That employment has ended."),
    "contract_not_draft": _("Only a draft contract can be changed or take effect."),
    "contract_over": _("That contract has already ended."),
    "private_details": _("You may not see or change private details."),
}

FIELD_MESSAGES = {
    "invalid_staff_number": _("Use letters, numbers and - / _ . (at most 30)."),
    "staff_number_taken": _("Another staff record has that number."),
    "invalid_staff_status": _("Choose active or left."),
    "invalid_employment_type": _("Choose full_time, part_time, contract, casual or intern."),
    "invalid_arrangement": _("Choose onsite, remote or hybrid."),
    "invalid_end_reason": _("Choose resigned, dismissed, redundant, contract_ended, retired, died or other."),
    "invalid_contract_kind": _("Choose permanent, fixed_term, probation, internship or consultancy."),
    "invalid_warning_level": _("Choose verbal, written or final."),
    "ends_before_it_starts": _("It ends before it starts."),
    "manager_is_self": _("A person does not manage themselves."),
    "manager_not_a_member": _("Only a member of this place can manage."),
    "same_position": _("They already hold that position."),
    "no_such_position": _("There is no such position here."),
    "no_such_person": _("There is no such person."),
    "invalid_email": _("This is not an email address."),
    "invalid_phone": _("This is not a phone number."),
    "invalid_date": _("This is not a date."),
}
