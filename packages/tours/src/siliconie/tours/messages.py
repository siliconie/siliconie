"""English texts for tours' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_tour": _("There is no such tour here."),
    "no_such_departure": _("There is no such departure here."),
    "no_such_tour_booking": _("There is no such tour booking here."),
    "departure_not_scheduled": _("That departure is already cancelled or done."),
    "departure_not_open": _("That departure doesn't take bookings."),
    "departure_not_started": _("That departure hasn't set off yet."),
    "not_enough_seats": _("There aren't enough seats left on that departure."),
    "tour_booking_not_requested": _("That booking isn't waiting for an answer."),
    "tour_booking_not_open": _("That booking is already cancelled, declined or completed."),
}

FIELD_MESSAGES = {
    "tour_slug_taken": _("Another tour here has that address."),
    "invalid_tour_category": _("Choose safari, beach, culture, trek, city, adventure or other."),
    "invalid_tour_difficulty": _("Choose easy, moderate or hard."),
    "invalid_booking_mode": _("Choose instant or request."),
    "tour_needs_a_price": _("Give the tour a price before publishing it."),
    "invalid_itinerary": _("Give each day of the itinerary a day number within the tour and a title."),
    "invalid_cancellation_policy": _("Give each step days before setting off and a refund percent."),
    "departure_in_the_past": _("A departure starts after today."),
    "fewer_seats_than_booked": _("More seats than that are booked already."),
    "group_too_big": _("That's more people than the tour takes in one booking."),
    "too_many_travellers": _("There are more travellers than seats booked."),
    "traveller_too_young": _("A traveller is younger than the tour allows."),
}
