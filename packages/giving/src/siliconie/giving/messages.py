"""English texts for giving's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_fund": _("There is no such fund here."),
    "no_such_gift": _("There is no such gift here."),
    "no_such_pledge": _("There is no such pledge here."),
    "no_such_statement": _("There is no such statement here."),
    "online_giving_unavailable": _("Giving online isn't available here."),
    "gift_not_recorded": _("Only a recorded gift can be voided."),
    "pledge_not_open": _("That pledge is already kept or cancelled."),
    "nothing_given_that_year": _("Nothing was given that year to funds that go on statements."),
    "statement_voided": _("That statement is already voided."),
}

FIELD_MESSAGES = {
    "fund_code_taken": _("Another fund here has that code."),
    "invalid_fund_category": _("Choose tithe, offering, thanksgiving, first_fruits, building, missions, welfare, "
                               "special or other."),
    "invalid_giving_method": _("Choose cash, mobile_money, bank_transfer, cheque, card or other."),
    "invalid_pledge_frequency": _("Choose one_time, weekly, monthly, quarterly or yearly."),
    "no_such_open_pledge": _("There is no such open pledge here."),
    "pledge_of_someone_else": _("That pledge is for another person or fund."),
    "given_in_the_future": _("A gift can't be given in the future."),
    "ends_before_it_starts": _("It ends before it starts."),
    "instalment_above_total": _("An instalment can't be more than the whole pledge."),
}
