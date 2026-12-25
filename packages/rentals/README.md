# siliconie-rentals

Letting property: a landlord's or agent's properties, their units, the leases they are let on and the tenants.

- **Properties** (a block of flats, a house, shops, a hostel, land) have **units**, each with its usual rent and
  deposit. A unit is vacant, let, or under maintenance.
- **Leases** let a vacant unit to a tenant, who has an account or is just a name, phone and email. A lease has its
  rent, deposit, the day of the month rent is due (1 to 28), and maybe an end date.
- **Rent and deposits are billed through `billing`:** the deposit and the first month when the lease starts, then
  each month a few days before it is due (`rentals.bill_days`, 7 by default). Tenants pay the invoices online with
  any provider the place set up, or the place records cash and bank payments in billing; billing reminds them before
  and after the due day. Each charge follows its invoice: billed, paid, or called off.
- **Extra charges** (water, electricity, a repair) are billed the same way. `rentals.rent.bill_month` bills a whole
  month at once, to catch up or bill ahead.
- **What is owed:** each lease shows what was billed, paid and owed (the deposit apart), and the overview lists
  units let and vacant and the leases that owe.
- **Ending a lease** calls off unpaid rent for months after it ends, frees the unit, and gives back what was paid of
  the deposit less what the place keeps: refunded through billing where it was paid online, else noted to give back
  by hand.
- **Tenants** with an account see their leases, charges and the invoices to pay with `rentals.mine`, and are told
  when a lease starts and ends.

Staff use `rentals.property.*`, `rentals.unit.*`, `rentals.lease.*`, `rentals.charge.*`, `rentals.rent.bill_month`
and `rentals.overview`; a **Property agent** lets units and bills rent without changing the set-up. Repairs a tenant
reports can be kept as `cases`.
