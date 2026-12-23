# siliconie-events

Events with kinds of ticket, free or paid sign-up, a pass per seat, reminders and who came: a church's conference,
a club's match, a school's open day, a concert or a training workshop.

- **An event** has a title, a description, a kind (an open label), a start and end, a venue and/or an online link,
  and an optional overall capacity. It is for the place's **members** or for **everyone** signed in who has the
  link. It is drafted, then **published** (it needs a start, a place to be and a ticket), and can be **called off**
  with a reason.
- **Tickets** (up to 20 kinds): free or priced in a currency, with an optional number of seats, how many one person
  may take, a sales window and an on-sale switch. A price can't change once people hold the ticket.
- **Registering.** A free seat is confirmed at once. A priced one goes through `payments` (mobile money or card) and
  is held for 30 minutes until the payment is confirmed; unpaid seats go back on sale. The last seat is sold once.
  Without `payments` installed, only free tickets can be taken.
- **Passes.** Each confirmed seat gets a pass from `passes`, shown as a code or QR and checked at the door; the
  event counts who came. Cancelled seats' passes stop working.
- **The online link** is shown only to people holding a seat (and staff).
- **Staff** see seats taken, money and who came per ticket; add guests by hand (a speaker, a seat paid in cash); and
  cancel anyone's seats, refunding paid ones where payments can.
- **Members** can give up free seats before the event starts; a paid seat is the organiser's to cancel and refund.
- **Changes.** When a published event's time or place changes, seat holders are told. A day before it starts they're
  reminded (at the new time, if it moved). Calling it off cancels every seat, refunds paid ones where possible and
  tells everyone.
- **Personal data.** An export lists what someone registered for and paid. Erasing them clears names on
  registrations; the records stay with the place.

## Errors

`no_such_event`, `no_such_ticket`, `no_such_registration`, `event_not_draft`, `event_cancelled`, `event_not_open`,
`event_over`, `event_started`, `ticket_not_on_sale`, `ticket_has_registrations`, `sold_out`,
`paid_tickets_unavailable`, `registration_cancelled`, `ask_the_organiser`; fields: `invalid_event_status`,
`invalid_event_visibility`, `invalid_registration_status`, `ends_before_it_starts`, `say_where`, `add_a_ticket`,
`start_passed`, `invalid_url`, `invalid_currency`, `too_many_tickets`, `fewer_than_taken`, `too_many_seats`,
`say_who_it_is_for`, `out_of_range`.
