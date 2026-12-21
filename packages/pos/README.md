# siliconie-pos

The till. A cashier rings up a sale; the prices come from inventory, never from the till; the stock leaves inventory;
and the money is kept in the place's books, all in one step.

- **Selling.** `pos.sale.create` takes the till's own `reference`, the `lines` (a variant and a quantity each; kilos
  and litres to three decimals) and the way of paying:
  - `cash`: done at once. `tendered` is what was handed over (empty: the exact amount); the answer has the `change`.
  - `mobile_money`: payments asks the buyer's `phone`. The sale `waiting` holds the stock for 15 minutes and is `done`
    once the money comes, or `failed`. `pos.sale.check` asks the provider again when the buyer says they paid.
  - `credit`: charged to a customer of `siliconie-credit`, refused past their limit. Needs `credit.charge` too.
- **Sent twice.** The same `reference` again answers the first sale, whatever else it says, even when both arrive at
  the same moment. So a till that lost its connection may send its queue again safely. A sale rung up without a
  connection says when with `sold_at`, up to 30 days back; mobile money is only paid now.
- **Receipts.** Each place numbers its sales 1, 2, 3 (`number`). `pos.sale.show` has the lines as sold, with titles and
  prices kept as they were, and the place's name. `pos.sale.list` filters by status, way of paying, cashier, and
  `since` for a till catching up.
- **Voiding.** `pos.sale.void`, with a reason, puts the stock back and the money right: cash out of the books, credit
  called off in credit, mobile money sent back. A sale still waiting is called off, and its money is sent back if it
  comes after all. Managers are told, with `siliconie-notifications`.
- **Takings.** `pos.summary` for a day or a range of days, where the place is (`pos.time_zone`): by day, by way of
  paying and by cashier, with voided sales counted apart.

## The books

| Sale | Debit | Credit | Posted by |
|---|---|---|---|
| Cash | Cash | Sales | pos |
| Mobile money | Mobile money | Sales | finance, once the payment comes |
| Credit | Money owed to us | Sales | credit |
| Void of cash | Sales | Cash | pos |
| Void of mobile money | Refunds given | Mobile money | finance, once the refund goes |

The place's `finance.purpose_accounts` can send `pos.sale` payments to another income account.

## Good to know

- Inventory decides whether stock may go below zero (`inventory.refuse_when_out`).
- Items that need a time slot, and digital goods, are not sold at the till: they need a named buyer.
- Prices are inventory's full prices, tax included, and the whole price is booked as sales. Promotions do not apply
  at the till yet.
- Roles: owner and manager do everything; a cashier sells and sees sales but does not void.
