"""English texts for warehouse's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "location_not_found": _("There is no such location here."),
    "location_taken": _("This warehouse already has a location with that code."),
    "lot_not_found": _("There are no such goods here."),
    "lot_in_bond": _("These goods wait for customs and cannot go out yet."),
    "not_enough_stock": _("There is not that much left to take."),
    "release_not_found": _("There is no such release."),
    "release_closed": _("This release can no longer change that way."),
}

FIELD_MESSAGES = {
    "invalid_location_kind": _("Choose rack, floor, cold or bonded."),
    "bonded_location_required": _("Goods awaiting customs go in a bonded location."),
    "declaration_not_for_client": _("This customs declaration is not for that client."),
}
