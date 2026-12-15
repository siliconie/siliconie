# siliconie-settlement

What places owe each other for work they do together. Packages record entries as it happens (a carrier collected
cash on delivery for a shop, a shop owes a carrier its delivery fee, an approved claim), once per kind and
source. Entries between two places in one currency net off; the place that owes pays the net out, recorded by
hand (cash, bank) or sent through payments (mobile money, counted once it succeeds, given back if it fails).

Staff use `settlement.balance.list`, `settlement.entry.list` and `settlement.payout.*`; packages use
`siliconie.settlement.interface.api`.
