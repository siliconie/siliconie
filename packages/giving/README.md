# siliconie-giving

Giving for a church, a mosque, a charity or an alumni body: the funds people give to, gifts and their receipts,
pledges, and yearly giving statements.

- **Funds** (tithe, offering, thanksgiving, building, missions, welfare...) each say whether people may give to them
  online and whether they go on statements.
- **Gifts** are recorded by the treasury (cash, mobile money, a bank transfer, a cheque) or given online through
  `payments`, with whichever provider the place's rules pick. A gift counts once it is recorded or its payment comes
  through, and gets a receipt number (`R-2026-00001`, prefix `giving.receipt_prefix`), counted once a year per
  place, never used twice. A gift may be anonymous, kept from everyone but the treasury.
- **A gift is never changed.** A wrong one is voided, with who did it and why, and entered again; a gift given
  online is refunded where payments can.
- **Pledges:** a person promises a total to a fund (once, or weekly, monthly...). Gifts towards it count as its
  progress; when they reach the total it is kept, and the giver is thanked.
- **Totals** by fund and by method for any dates.
- **Statements:** a person's gifts in a year by fund, numbered and kept as they were when issued; a newer one
  replaces the last.
- **Notifications** (where installed): thanks for each gift, a pledge kept, a statement ready.

The **Treasurer** runs giving; **Records gifts** enters gifts and pledges without voiding or issuing statements.
Members use `giving.funds`, `giving.give`, `giving.mine`, `giving.pledge`, `giving.pledges.mine` and
`giving.statements.mine`. Campaigns with a goal are `fundraising`.
