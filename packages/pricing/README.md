# siliconie-pricing

Rate cards. A rate says what a place charges for a service (`logistics.delivery`, a ride, a hire) in an area
(regions and districts, or a circle round a point): a base, so much per kilogram begun and per kilometre,
surcharges (an amount or a percent), a minimum, and free when the goods are worth enough.

`pricing.quote` (and `api.quote`) finds the rates whose area fits an address most closely and charges the
cheapest, line by line. Logistics keeps its delivery zones here.
