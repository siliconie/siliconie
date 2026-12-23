"""English texts for pos's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_sale": _("There is no such sale here."),
    "pos_not_for_sale": _("This is not for sale now."),
    "pos_not_at_till": _("This cannot be sold at the till: it needs a time slot or a named buyer."),
    "pos_wrong_currency": _("This is priced in another currency than the place's books."),
    "pos_nothing_to_pay": _("There is nothing to pay. Free things need no sale."),
    "pos_not_enough_cash": _("That is less cash than the sale comes to."),
    "pos_already_voided": _("This sale was already voided."),
    "pos_sale_failed": _("This sale was never paid, so there is nothing to void."),
}

FIELD_MESSAGES = {
    "pos_bad_amount": _("Give an amount with at most two decimals, such as 2000 or 2000.50."),
    "pos_bad_quantity": _("Give a quantity above zero with at most three decimals."),
    "pos_too_many_lines": _("A sale has at most 200 lines."),
    "pos_no_such_variant": _("There is no such thing for sale here."),
    "pos_bad_reference": _("Give the till's reference: up to 64 characters, no spaces."),
    "pos_bad_method": _("Choose cash, mobile_money, card or credit."),
    "pos_bad_status": _("Choose waiting, done, failed or voided."),
    "pos_needs_timezone": _("Give the time with its time zone."),
    "pos_in_the_future": _("This time has not come yet."),
    "pos_too_old": _("This sale is too old to send now. Record it another way."),
    "pos_mobile_money_now": _("Mobile money and cards are paid now, not for a sale rung up earlier."),
    "pos_end_before_start": _("The last day comes before the first."),
    "pos_too_many_days": _("Ask for a year at most."),
}
