# siliconie-freight

Sea and air freight booked on scheduled departures (`schedules`, services `freight.sea` and `freight.air`).
A shipper books space (`freight.booking.request`), which is held on the departure; the carrier confirms it with
a charge and a bill number (a bill of lading or air waybill), or rejects it, and records the cargo loaded,
departed, arrived and released. Once loaded, the shipper owes the charge (`settlement`). Bookings are claimable
(`claims`): against the carrier, by the shipper, up to the goods' value. Anyone can follow a booking by its bill
number (`freight.track`).
