"""What payments' codes mean, for people."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "payment_not_found": _("There is no such payment."),
    "payments_not_set_up": _("No payment provider here takes this kind of payment yet."),
    "ledger_account_not_found": _("There is no such ledger account."),
    "escrow_needs_custody": _("This way of paying needs the platform to hold this place's money."),
    "opening_needs_custody": _("A balance brought from another system needs the platform to hold this place's money first."),
    "escrow_unknown": _("The money this payment should come from was not found."),
    "posting_not_found": _("There is no such posting."),
    "posting_key_used": _("A different posting was already recorded under this reference."),
    "posting_not_reversible": _("This posting follows a payment, so it cannot be undone by hand."),
    "posting_reversed": _("This posting was already undone."),
    "place_not_found": _("There is no such place."),
    "payment_provider_not_found": _("There is no such payment provider."),
    "same_provider": _("Choose two different providers."),
    "transfer_not_allowed": _("Money moves this way only between two different balances: a place's, the fees or "
                              "suspense."),
    "nothing_held": _("Nothing from this payment is held in suspense."),
    "invalid_account_status": _("Choose active, frozen or closed."),
    "account_already_closed": _("This account is closed for good."),
    "account_not_empty": _("Only an account with nothing in it can be closed."),
    "fee_rule_not_found": _("There is no such fee rule."),
}

FIELD_MESSAGES = {
    "invalid_amount": _("Give an amount above zero, with at most two decimals."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "invalid_method": _("Choose mobile money, bank or card."),
    "invalid_account": _("This is not a phone number or account number that money can go to."),
    "invalid_network": _("This is not the name of a mobile network or bank."),
    "invalid_payment_purpose": _("A purpose is a name such as finance.invoice."),
    "too_long": _("This is too long."),
    "not_refundable": _("Only a payment that was received can be given back."),
    "refund_too_large": _("That is more than is left to give back from this payment."),
    "currency_mismatch": _("Every account in a posting must be in its currency."),
    "unbalanced_posting": _("A posting's amounts must add up to zero."),
    "account_closed": _("This account is closed."),
    "account_frozen": _("This account is frozen: nothing goes in or out."),
    "insufficient_balance": _("There is not enough money in the balance for this."),
    "insufficient_float": _("The provider does not hold enough of the platform's money for this. Fund it first."),
    "invalid_fee": _("Give an amount of zero or more, with at most two decimals; a percentage is at most 100."),
    "fee_range_reversed": _("The most a fee may be cannot be less than the least."),
    "fee_exceeds_amount": _("The fee would leave nothing to send. Send a larger amount."),
    "invalid_direction": _("Choose collect or payout."),
    "invalid_payer": _("The payer's details are not right: a name, email, phone, address, city, region, postcode "
                       "and a two-letter country, each short."),
    "invalid_return_url": _("Give an https address to come back to."),
    "invalid_ledger_reference": _("Give a reference of at most 100 characters, such as the deposit slip's number."),
}
