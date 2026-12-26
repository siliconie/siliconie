"""English texts for bookings' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_service": _("There is no such service here."),
    "no_such_resource": _("There is no such resource here."),
    "no_such_block": _("There is no such time away here."),
    "no_such_booking": _("There is no such booking here."),
    "slot_taken": _("That time isn't free. Pick another."),
    "too_soon_to_book": _("That's too soon to book. Pick a later time."),
    "too_far_ahead": _("That's too far ahead to book yet."),
    "deposits_unavailable": _("Deposits can't be paid here."),
    "booking_not_waiting": _("That booking isn't waiting for an answer."),
    "booking_not_open": _("That booking is already done or cancelled."),
    "booking_started": _("That booking has already started."),
    "too_late_to_move": _("It's too late to move that booking. Ask the place."),
    "booking_not_confirmed": _("Only a confirmed booking can be marked done or a no-show."),
    "booking_not_started": _("That booking hasn't started yet."),
    "booking_not_today": _("That booking is more than half a day away."),
}

FIELD_MESSAGES = {
    "deposit_above_price": _("The deposit can't be more than the price."),
    "invalid_open_to": _("Choose members or anyone."),
    "no_such_resource_here": _("There is no such resource here."),
    "not_a_member_of_the_place": _("That person is not a member here."),
    "invalid_resource_kind": _("Choose person, room or thing."),
    "invalid_time_zone": _("Choose a time zone such as Africa/Dar_es_Salaam."),
    "invalid_booking_hours": _("Give each day (0 for Monday) with a start and end, such as 09:00 to 17:00, "
                               "not overlapping."),
    "needs_time_zone": _("Give the time with its time zone, such as 2026-12-22T09:00:00+03:00."),
    "ends_before_it_starts": _("It ends before it starts."),
    "too_many_days": _("Search at most 31 days at a time."),
}
