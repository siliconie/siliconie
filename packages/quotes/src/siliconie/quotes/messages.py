"""English texts for quotes' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_quote_request": _("There is no such request for a quote."),
    "no_such_quote": _("There is no such quote."),
    "quote_request_closed": _("That request is closed."),
    "quote_not_a_draft": _("Only a draft quote can change or be sent."),
    "quote_not_open": _("That quote can't be answered or withdrawn now."),
    "quote_ran_out": _("That quote's last day has passed."),
}

FIELD_MESSAGES = {
    "invalid_quote_lines": _("Give each line a description, a quantity and a unit price, at most 100 lines."),
    "needed_by_passed": _("That day has passed."),
    "valid_until_passed": _("A quote's last day can't be in the past."),
}
