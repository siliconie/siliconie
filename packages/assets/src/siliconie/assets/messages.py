"""English texts for assets' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "asset_not_found": _("There is no such asset here."),
    "asset_kind_unknown": _("That kind of asset is not known here."),
}

FIELD_MESSAGES = {
    "invalid_asset_mode": _("That is not a way this kind of asset moves."),
    "invalid_asset_status": _("Use available, in_use, maintenance or retired."),
}
