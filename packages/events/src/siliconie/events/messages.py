"""English texts for events' error codes."""
from django.utils.translation import gettext_lazy as _

MESSAGES = {
    "no_such_event": _("There is no such event here."),
    "no_such_ticket": _("There is no such ticket here."),
    "no_such_registration": _("There is no such registration here."),
    "event_not_draft": _("Only a draft event can be published."),
    "event_cancelled": _("That event was called off."),
    "event_not_open": _("That event is not open for registration."),
    "event_over": _("That event is over."),
    "event_started": _("That event has started."),
    "ticket_not_on_sale": _("That ticket is not on sale now."),
    "ticket_has_registrations": _("People hold this ticket. Take it off sale instead."),
    "sold_out": _("Not enough seats are left."),
    "paid_tickets_unavailable": _("This place can't take payments for tickets yet."),
    "registration_cancelled": _("That registration was cancelled already."),
    "ask_the_organiser": _("Ask the organiser to cancel a paid seat."),
}

FIELD_MESSAGES = {
    "invalid_event_status": _("Choose draft, published or cancelled."),
    "invalid_event_visibility": _("Choose place or everyone."),
    "invalid_registration_status": _("Choose pending, confirmed or cancelled."),
    "ends_before_it_starts": _("It ends before it starts."),
    "say_where": _("Give a venue or an online link."),
    "add_a_ticket": _("Add at least one ticket."),
    "start_passed": _("Its start has passed."),
    "invalid_url": _("Give an address starting with https://."),
    "invalid_currency": _("A currency is a three-letter code, such as TZS."),
    "too_many_tickets": _("An event has at most 20 kinds of ticket."),
    "fewer_than_taken": _("More seats are taken than that."),
    "too_many_seats": _("That is more seats than one person may take."),
    "say_who_it_is_for": _("Choose a person or give a name."),
    "out_of_range": _("This number is out of range."),
}
