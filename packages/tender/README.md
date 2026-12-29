# siliconie-tender

Ask for offers, take sealed bids until a deadline, judge them, and award one.

- **Buyers** use `tender.tender.*`, `tender.question.*`, `tender.offer.*` and `tender.award.*`. The priced list is a bill
  edited with `siliconie-boq`; scorers score with `siliconie-scoring`; awards go through `siliconie-approvals`.
- **Bidders** use `tender.bid.*` for their place or `tender.mine.*` for themself. `siliconie-credentials` keeps the
  licences they hand over.
- **Anyone** can look at public tenders with `tender.public.*`.

A tender also says how the buyer procures (`method`), when the site can be visited, and the least a bid security must
be (`security_amount`). `notes` are the staff's own: nobody outside sees them.

Only the deadline closes a tender. Prices show after the bids were judged, in the same step as the ranking. See
`spec/plans/tender.md`.
