# siliconie-finance

A place's books for Siliconie, kept by double entry: a chart of accounts, a journal whose entries always balance,
money in, out and back through payments, and reports.

## What it offers

- **A book per place.** It opens the first time finance is used there, in the currency of `finance.currency`
  (TZS unless changed), with a standard chart:

  | Code | Account | Type |
  |---|---|---|
  | 1000, 1100, 1200, 1300 | Cash, Mobile money, Bank, Money owed to us | asset |
  | 2000 | Money we owe | liability |
  | 3000 | Owner's equity | equity |
  | 4000, 4100, 4900 | Sales, Refunds given, Other income | income |
  | 5000, 5100 | General expenses, Payments sent | expense |

  Accounts can be added, renamed and retired. The ones finance books payments to keep a *role*, so they can be
  renamed but not retired.
- **A journal.** Every entry has two lines or more, each a debit or a credit, and its debits equal its credits.
  Entries are numbered in order and never change: a reversing entry undoes one.
- **Money in, out and back.**
  - Money that already moved, such as cash at the counter, is *recorded* (`finance.money.record_in`,
    `.record_out`).
  - Money that moves through payments is *asked for* (`finance.money.collect`, `.pay_out`, `.refund`) and booked
    by itself when the payment succeeds: to the account chosen, against Mobile money (or the Bank, for banks and
    cards).
  - A failed payment books nothing.
- **Every payment is booked.** Payments made by other packages are booked once, when they succeed:
  - to the account `finance.purpose_accounts` names for their purpose, such as `{"school.fee": "4200"}`;
  - otherwise to Sales for money in, Payments sent for money out, and Refunds given for refunds.

  A package can fix where its own payments go with a `finance.purpose` plug-in. That comes first, and holds for their
  refunds: paying back a debt lowers what is owed to the place and is never a sale.

  A payment in another currency than the book's is not booked.
- **Reports.**
  - A trial balance up to a day: every account's debits, credits and balance, and whether they agree.
  - A summary over a time: income, expenses and what is left, and what the place holds, owes and has earned at
    its end.
  - A ledger of one account.
- **For other packages.** `siliconie.finance.interface.api` finds accounts by code and posts entries for a
  `source` of their own, once per `reference`.
- **Personal data.** A person's export lists the entries they posted. Closing their account keeps the entries and
  forgets who posted them.

## Roles

| Role | May |
|---|---|
| Owner | everything |
| Manager | see the books, post entries, record money, ask people to pay |
| Accountant | see the books, post entries, record money, change the chart of accounts |

Sending money (`finance.pay_out`) and giving it back (`finance.refund`) are for owners unless granted.

## Operations

| Operation | |
|---|---|
| `finance.book.show`, `finance.account.list`, `.create`, `.update` | the book and its chart |
| `finance.entry.list`, `.show`, `.post`, `.reverse` | the journal |
| `finance.money.record_in`, `.record_out`, `.collect`, `.pay_out`, `.refund`, `.list` | money |
| `finance.report.trial_balance`, `.summary`, `.ledger` | reports |
