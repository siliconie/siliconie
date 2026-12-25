"""English texts for payroll's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_deduction": _("There is no such deduction here."),
    "no_such_run": _("There is no such pay run here."),
    "no_such_payslip": _("There is no such payslip."),
    "no_such_person": _("There is no such person."),
    "run_draft": _("That pay run is still a draft."),
    "run_approved": _("That pay run is approved. Reopen it first."),
    "run_paid": _("That pay run was paid."),
    "run_cancelled": _("That pay run was cancelled."),
    "prepared_it_yourself": _("Someone other than whoever prepared it approves a pay run."),
    "own_pay_in_run": _("Nobody approves a pay run with their own pay in it."),
    "approved_it_yourself": _("Someone other than whoever approved it sends a pay run's pay."),
    "payouts_unavailable": _("Paying out isn't available here. Record the payment by hand."),
    "payouts_started": _("Pay has started going out for that run."),
    "payslip_already_paid": _("That payslip's pay has gone out or is on its way."),
    "no_pay_to": _("Say where this person's pay goes first."),
    "not_on_the_staff_here": _("You are not on the staff here."),
}

FIELD_MESSAGES = {
    "invalid_pay_amount": _("Give an amount of money, not below nothing, to the cent."),
    "invalid_pay_percent": _("Give a percentage from 0 to 100."),
    "invalid_bands": _("Give bands in rising order, each with where it starts and its rate."),
    "invalid_deduction_kind": _("Choose percent, fixed or bands."),
    "invalid_basis": _("Choose gross or taxable."),
    "employer_not_before_tax": _("What the employer pays does not come off pay before tax."),
    "no_such_deduction_template": _("There is no such template."),
    "period_ends_before_start": _("It ends before it starts."),
    "period_too_long": _("A pay run covers at most 31 days."),
    "paid_before_period": _("It is paid before the period starts."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "not_on_the_staff": _("Everyone in a pay run is on the staff here."),
    "invalid_pay_to_method": _("Choose mobile_money or bank."),
}
