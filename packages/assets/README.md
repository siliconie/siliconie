# siliconie-assets

What a place uses to do its work: vehicles, vessels, aircraft and machines, with what identifies each (a plate, a
registration, a serial), how it moves, how much it carries (kilograms, cubic metres, seats) and its state
(available, in use, in maintenance, retired).

Kinds are types under `assets.asset`; a package adds its own with `TypeSpec(..., extends="assets.asset")`.
Staff use `assets.asset.list/show/create/update`; packages use `siliconie.assets.interface.api`.
