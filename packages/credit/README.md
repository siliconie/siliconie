# siliconie-credit

Customers who buy now and pay later. A place keeps its customers, how much credit each may have, what each owes, and
every change to that, in its own books.

- **Customers.** `credit.customer.create`, `.update`, `.list`, `.show`: a name, a phone, notes for staff, and a limit.
  With a `handle`, the customer is linked to a person on the platform, who then sees what they owe. `.deactivate` only
  when nothing is owed either way; `.activate` brings them back.
- **Credit.** `credit.account.limit` sets the most they may owe; `0` means no credit. A lower limit than what they owe
  is allowed: they take no more until they are under it. `.freeze` stops new credit for now; they can still pay.
- **Changes.** `credit.transaction.charge` (refused past the limit, when frozen, or for a former customer),
  `.payment` (money that came in at the place: cash, mobile money or bank), `.adjust` (with a reason, such as giving up
  on a debt), and `.undo` (a mistake, taken back in the books too). Nothing is ever changed or deleted; both stay in
  the history, `credit.transaction.list`. More than is owed is refused unless `keep_extra` says it is an advance.
- **Paying online.** `credit.repayment.ask` asks for the money on the customer's phone through payments, with the
  purpose `credit.repay`. It counts only once payments says the money came, and only once however often that is said.
  `credit.repayment.refund` sends some back; they owe it again once it has gone.
- **Who owes.** `credit.receivables`: those who owe, whoever has owed longest first, with the totals and how many are
  near their limit.
- **The customer.** `credit.mine` lists what one owes each place, `credit.mine.statement` the history, `credit.mine.pay`
  pays on one's phone, and `credit.mine.leave` unlinks oneself; what is owed stays with the place. Staff notes are never
  shown to the customer.

For other packages, such as a till, `siliconie.credit.interface.api`:

```python
credit.charge(ctx, customer_id, "12000", source="pos", reference=str(sale.id), note="Receipt 104")
credit.cancel(ctx, source="pos", reference=str(sale.id), reason="Sale voided")
```

The same sale asked again answers the first charge. A sale called off cannot be charged again under its reference.

## The books

Every change is written to the place's books (`siliconie-finance`) in the same transaction, so the two never disagree:
what all customers owe is always the balance of "Money owed to us" (1300).

| Change | Debit | Credit |
|---|---|---|
| Charge | Money owed to us | Sales, or the income account named |
| Payment at the place | Cash, Mobile money or Bank | Money owed to us |
| Adjustment, more | Money owed to us | Other income, or the account named |
| Adjustment, less | General expenses, or the account named | Money owed to us |
| Payment online | Mobile money (finance books it) | Money owed to us |
| Undo | the other way round | |

Credit tells finance, with a `finance.purpose` plug-in, that payments for `credit.repay` lower what is owed. Without
that they would be booked as sales and the sale would count twice. A place's own `finance.purpose_accounts` cannot
change it.

## Good to know

- Amounts are exact decimals to the cent and in the book's currency, never rounded.
- What a customer owes changes only while their record is held, so two tills selling to one customer at the same
  moment cannot both pass the limit.
- Events: `credit.movement.made`, `credit.limit.near` (90 percent or all of it used), `credit.repayment.settled`.
  With `siliconie-notifications`, the linked customer is told of each change and managers of a limit nearly used.
- Roles: owner and manager do everything; a cashier adds customers, sells on credit, records and asks for payments;
  an accountant records payments and puts mistakes right. Setting limits needs `credit.limits`.
