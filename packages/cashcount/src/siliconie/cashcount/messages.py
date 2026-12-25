"""English texts for cash count's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_count_sheet": _("There is no such count sheet here."),
    "count_sheet_not_a_draft": _("That count sheet isn't a draft any more."),
    "not_your_count_sheet": _("Only whoever counted it can change that sheet."),
    "count_sheet_is_empty": _("Count something onto the sheet first."),
    "count_sheet_not_submitted": _("That count sheet isn't waiting to be signed off."),
    "counter_cannot_sign": _("Whoever counted a sheet can't sign it off."),
    "signed_already": _("You have signed that sheet off already."),
    "count_sheet_voided": _("That count sheet is already voided."),
}

FIELD_MESSAGES = {
    "too_many_count_lines": _("A sheet has at most 60 lines."),
    "invalid_count_method": _("Choose cash, cheque, mobile_money or other."),
    "invalid_denominations": _("Give each note or coin's value and how many, such as {\"10000\": 3}."),
    "notes_do_not_add_up": _("The notes and coins counted don't add up to the amount."),
    "no_such_destination": _("A line goes somewhere that doesn't exist here."),
    "counted_in_the_future": _("A sheet can't be counted in the future."),
}
