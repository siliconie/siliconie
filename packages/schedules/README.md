# siliconie-schedules

Timetables with capacity. A place runs a service (`freight.sea`, `ferry.passenger`...) from one place to another
on set weekdays and times in its time zone; each run is a departure that can carry so much (`kg`, `m3`, `seats`).
Departures are made from the timetables when someone asks for their days, or added by hand; packages hold part
of one for their bookings and let it go.

Staff use `schedules.timetable.*` and `schedules.departure.*`; anyone can search public departures with
`schedules.departure.search`; packages use `siliconie.schedules.interface.api` (`hold`, `release`).
