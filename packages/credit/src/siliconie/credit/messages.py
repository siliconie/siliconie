"""English texts for credit's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_customer": _("There is no such customer here."),
    "no_such_movement": _("There is no such transaction here."),
    "no_such_repayment": _("There is no such payment here."),
    "credit_closed": _("They are not a customer any more. Activate them first."),
    "credit_frozen": _("Their credit is frozen. They can still pay."),
    "credit_over_limit": _("This would take them over their credit limit."),
    "credit_more_than_owed": _("That is more than is owed."),
    "credit_not_settled": _("Something is still owed. Settle it first."),
    "credit_already_charged": _("This sale was already charged, to another customer or for another amount."),
    "credit_already_undone": _("This was already undone."),
    "credit_paid_online": _("This was paid online. Send the money back instead."),
    "credit_undone_elsewhere": _("This belongs to a sale. Call the sale off instead."),
    "credit_payment_waiting": _("A payment for all of this is already waiting on a phone."),
    "credit_phone_needed": _("Give the phone number that will pay."),
    "credit_not_online": _("This was not paid online."),
}

FIELD_MESSAGES = {
    "credit_bad_amount": _("Give an amount with at most two decimals, such as 2000 or 2000.50."),
    "credit_bad_phone": _("Give a phone number, such as +255712345678."),
    "credit_bad_email": _("Give an email address, such as asha@example.com."),
    "credit_bad_method": _("Choose cash, mobile_money or bank."),
    "credit_person_taken": _("This person is already linked to another customer here."),
    "credit_account_unknown": _("There is no such account in the books that can be used here."),
}
