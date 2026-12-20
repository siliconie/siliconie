"""What billing's codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "invoice_not_found": _("There is no such invoice."),
    "invoice_not_draft": _("Only a draft invoice can be changed."),
    "invoice_not_open": _("This invoice is not open for payment."),
    "invoice_managed": _("This invoice's payments are kept where it came from. Pay, record or undo them there."),
    "invoice_to_a_place": _("This invoice is made out to a business, so others cannot be asked to pay it."),
    "payment_waiting": _("An online payment is still waiting. See how it ends first."),
    "invoice_empty": _("An invoice needs at least one line and a total above zero."),
    "invoice_has_payments": _("This invoice has payments: cancel them before voiding it."),
    "instalment_not_found": _("There is no such instalment."),
    "instalment_settled": _("This instalment is already paid or waived."),
    "payment_not_found": _("There is no such payment."),
    "payment_cannot_move": _("A payment cannot move to that status from where it is."),
    "online_is_paid_online": _("Online payments are made through the invoice's link."),
    "sign_in_to_ask": _("Sign in to ask others to pay this invoice."),
    "sign_in_to_claim": _("Sign in to keep this invoice among yours."),
    "invoice_not_yours": _("This invoice is not made out to an email address you have proved."),
    "payer_account_required": _("Give the mobile number, or for a card the email or phone, that pays."),
}

FIELD_MESSAGES = {
    "required": _("This is required."),
    "too_long": _("This is too long."),
    "too_many": _("There are too many of these."),
    "invalid": _("This value is not valid."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_amount": _("Give an amount above zero, with at most two decimals."),
    "invalid_quantity": _("Give a quantity above zero."),
    "invalid_tax_rate": _("A tax rate is a percentage from 0 to 100."),
    "invalid_percent": _("A percentage must be above 0 and at most 100."),
    "invalid_email": _("This is not an email address."),
    "invalid_date": _("This is not a date."),
    "invalid_payment_method": _("Choose how it was paid."),
    "due_before_issue": _("An invoice cannot be due before it is issued."),
    "instalments_out_of_order": _("Instalments must be in the order they are due."),
    "percents_not_100": _("The percentages must add up to 100."),
    "schedule_not_total": _("The instalments must add up to the invoice's total."),
    "more_than_balance": _("This is more than what is owed."),
    "customer_not_found": _("There is no such customer."),
    "customer_person_or_place": _("Name a person or a place, not both."),
}
