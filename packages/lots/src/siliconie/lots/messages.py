"""English texts for lots' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_lot": _("There is no such lot."),
    "lot_not_active": _("That lot is used up or recalled."),
}

FIELD_MESSAGES = {
    "invalid_lot_quantity": _("Give a quantity above nothing."),
    "invalid_lot_event": _("Choose moved, stored, tested, graded, packed, sold, used or note."),
    "invalid_lot_parts": _("Give each part a quantity, at most 50 parts, each lot once."),
    "invalid_lot_link": _("Choose merge or process."),
    "more_than_the_lot": _("That's more than the lot holds."),
    "lots_not_alike": _("Only lots in the same unit can be merged; process them instead."),
}
