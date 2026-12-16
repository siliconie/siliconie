# siliconie-logistics

Delivery on Siliconie.

- **Carriers:** any place can deliver: a shop with its own riders, or a delivery company listed for shops to
  choose. A carrier has zones (regions, and some districts if not all) with a fee, a rate per kilogram begun and a
  value from which delivery is free; drivers (members of the place) and vehicles.
- **Shipments:** a shop sends goods to its carrier (the `logistics.carrier` setting, or its own riders), offers
  them to a listed carrier that accepts or declines, or leaves them in the open pool where the first listed carrier
  to claim them gets them. Goods are picked up where the shop says it sends from (`logistics.send_from`, an
  address); a shop that says nothing gets no pick-up stop. The carrier gives them to a driver, who records picked
  up, on its way, delivered (with the recipient's code and who took it or a picture) or failed. Every step is kept.
- **Riders on the map:** a rider on the road says where they are (`logistics.delivery.here`), kept by tracking for
  every shipment they carry; dispatchers see each rider's latest place (`logistics.rider.where`), and recipients
  see their own parcel's.
- **Tracking:** anyone with the tracking code sees the status and steps, from and to which district and region,
  never names, phones or streets. Recipients see their own deliveries with the code to give at the door; someone
  sent a parcel by hand adds it with its tracking code and that code (`logistics.parcel.add`).
- **With commerce:** delivery quotes come from the shop's carrier, a paid order's goods become a shipment, and each
  step is reported back to the order.

Other packages use `siliconie.logistics.interface.api`.
