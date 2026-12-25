# siliconie-tours

Tours for a tour company, a safari outfitter, a climbing operator or a city guide.

- **A tour** has a title and address, a category, a region and destinations, how many days it lasts with an
  itinerary day by day, what's included and not, a price for adults and children, the youngest age allowed, the
  largest group in one booking, a deposit percent, when the balance is due, how long a booking is held for its
  deposit, and a cancellation policy (`[{"days_before": 30, "refund_percent": 100}, ...]`). It's a draft until
  published.
- **Departures** are dates with so many seats, and maybe their own price, guide and vehicle.
- **Anyone can read** a place's published tours and open departures without signing in.
- **Anyone signed in books** seats. Instant tours bill at once; others wait for the place to accept or decline.
  Through `billing`: the deposit now, the balance so many days before setting off, paid online with any provider
  or recorded by staff. Paying the deposit confirms the booking; paying both marks it paid; a deposit not paid in
  time gives the seats back.
- **Cancelling:** a traveller gets back what the policy they booked under says; the place cancelling a booking, or
  calling a departure off, sends everything back (by hand where it wasn't paid online).
- **Notifications:** how a booking stands, a departure called off, and a reminder before setting off.
- Staff see who's travelling on a departure and close it once it has run.

Roles: **Tour desk** answers and runs bookings; owners and managers also set up tours and departures.
