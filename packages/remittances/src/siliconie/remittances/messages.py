"""English texts for remittances' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_remittance_rule": _("There is no such remittance rule here."),
    "no_such_remittance": _("There is no such remittance here."),
    "too_many_remittance_rules": _("A place has at most 50 remittance rules."),
    "nothing_owed_there": _("No rule of that place applies here that month."),
    "remittance_started_already": _("A remittance to that place for that month is already started."),
    "remittance_not_open": _("That remittance is already confirmed or cancelled."),
    "remittance_not_a_draft": _("Only a draft remittance can be submitted."),
    "nothing_to_remit": _("Nothing is due on that remittance."),
    "remittance_not_submitted": _("That remittance isn't waiting for an answer."),
}

FIELD_MESSAGES = {
    "no_such_remittance_basis": _("Choose what the rule reads from the list."),
    "invalid_remittance_percent": _("Give a percent above 0 and at most 100."),
    "invalid_remittance_month": _("Give a month such as 2026-11."),
    "remittance_month_ahead": _("That month hasn't started yet."),
    "invalid_remittance_reach": _("Choose children or descendants."),
    "invalid_remittance_method": _("Choose cash, mobile_money, bank_transfer, cheque or other."),
    "paid_in_the_future": _("A payment can't be made in the future."),
    "ends_before_it_starts": _("It ends before it starts."),
}
