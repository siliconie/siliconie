"""English texts for schedules' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "timetable_not_found": _("There is no such timetable here."),
    "departure_not_found": _("There is no such departure."),
    "departure_full": _("This departure cannot carry that much more."),
    "departure_closed": _("This departure is no longer taking bookings."),
}

FIELD_MESSAGES = {
    "invalid_weekdays": _("Choose days from 0 (Monday) to 6 (Sunday)."),
    "invalid_times": _("Give times as HH:MM, such as 08:30."),
    "invalid_capacity": _("Give kg, m3 or seats as numbers of zero or more."),
    "invalid_schedule_service": _("Name the service with lower-case words joined by dots, such as freight.sea."),
    "invalid_time_zone": _("Choose a time zone such as Africa/Dar_es_Salaam."),
    "range_too_long": _("Ask for at most 62 days at a time."),
}
