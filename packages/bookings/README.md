# siliconie-bookings

Appointments and reservations for any place: a salon's stylists, a clinic's doctors, a hotel's rooms, a tour's
seats, a car for hire.

- **Services** are what people book: how long one lasts, time kept free after it, how many people one slot takes
  (one for a haircut, twenty for a tour), the price and a deposit, whether staff approve each booking, who may book
  (members, or anyone signed in), the least notice, how far ahead, and how late a booking can be cancelled with the
  deposit back.
- **Resources** deliver them: a person, a room or a thing, each with weekly opening hours in its time zone and time
  away (leave, repairs, holidays).
- **Open slots** come from the hours, every 30 minutes by default (`bookings.step_minutes`), less what is booked
  or away. Booking takes the resource asked for or the first free one; two people never get the same slot.
- **Deposits** go through `payments`, with whichever provider the place's rules pick. A booking is held for half an
  hour while its payment comes through, then the slot is freed.
- **The diary:** staff book for someone at the desk or on the phone (nothing paid up front), approve or decline
  requests, move and cancel bookings (a deposit paid is refunded), and mark each one done or a no-show. People
  cancel or move their own in good time; cancelling late keeps the deposit.
- **Notifications** (where installed): booked, declined, cancelled by the place, and a reminder the day before.

Staff use `bookings.service.*`, `bookings.resource.*`, `bookings.block.*`, `bookings.slots` and
`bookings.booking.*`; the **Front desk** role runs the diary without changing the set-up. People use
`bookings.services`, `bookings.slots.find`, `bookings.book`, `bookings.mine`, `bookings.cancel` and `bookings.move`.

- **For other packages,** `siliconie.bookings.interface.api` gives a booking at a place, and `arrive` marks a
  confirmed booking done when its person comes, up to half a day early (a clinic visit starts from one this way).
