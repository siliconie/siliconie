"""English texts for routing's error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "trip_not_found": _("There is no such trip here."),
    "stop_not_found": _("There is no such stop on this trip."),
    "trip_not_planned": _("Only a planned trip can be changed."),
    "trip_over": _("This trip is over."),
    "trip_crew_unknown": _("Choose someone on the place's active crew."),
    "trip_asset_unknown": _("Choose one of the place's assets in use."),
}

FIELD_MESSAGES = {
    "invalid_stop_kind": _("Use pickup, dropoff or visit."),
    "invalid_stop_status": _("Use arrived, done or skipped."),
    "too_many_stops": _("A trip has at most 100 stops."),
}
