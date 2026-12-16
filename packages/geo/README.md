# siliconie-geo

Places on the map, one way for every package:

- **Addresses**: `label, country, region, district, ward, street, notes` and a point (`lat`, `lng`), checked by
  `geo.address(...)`. `geo.public(...)` gives the part anyone may see (country, region, district).
- **Rough points**: an address typed with no point still has a rough one, the middle of its district or region
  (Tanzania's regions and the city districts): `geo.where(address)` gives `(point, exact)`.
- **Distance**: `geo.distance_km(a, b)` and `geo.box(centre, km)` for a cheap first filter.
- **Areas** a service covers: some regions (and maybe districts in them), or a circle round a point.
  `geo.covers(area, address)` says how closely it fits, so the closest area wins.
- **Saved addresses**: people keep up to 50 (`geo.address.list/add/update/remove`), one of them the default.

Other packages use it through `siliconie.geo.interface.api`.
