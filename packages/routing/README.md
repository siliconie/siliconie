# siliconie-routing

Trips with several stops in order. A trip belongs to a place: someone on its crew (roster) goes, maybe with one
of its assets, and stops to pick up, drop off or visit. Each stop says what it is for (`subject_type` and ids,
such as shipments) and how far along it is (arrived, done, skipped). `optimise` puts pick-ups first and then each
stop nearest the one before; the trip's length is measured between stops with points. A stop typed with no point
is placed roughly by its district or region (geo); each stop's `point` says where, and whether it is `exact`.

Staff use `routing.trip.*` and `routing.stop.update`; the person going uses `routing.trip.mine` and
`routing.stop.record`. Packages plan and settle stops through `siliconie.routing.interface.api`; routing emits
`routing.stop.recorded` and `routing.trip.finished`.
