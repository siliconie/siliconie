# siliconie-billing

Invoices a place issues, the instalments they are paid in, and the payments made against them.

## What it does

- **Invoices.** A draft has lines (a description, a quantity, a unit price and a tax rate) and its totals are
  worked out from them. Issuing gives it its number, `<prefix>-<year>-<0001>` (the place's
  `billing.number_prefix`, `INV` by default), and a link token anyone holding it may use to see and pay it. A
  draft may be changed or deleted; an issued invoice is voided instead, with a reason its customer is told.
- **Customers.** An invoice may be to a person on the platform, who sees it among their invoices from any place,
  or just to a name, email and phone. It may also be to another **place**: those who may there
  (`billing.received`, `billing.received.pay`) see it among the invoices the place was sent, pay it online or say
  how they paid. One online payment waits at a time, so two colleagues do not both pay it.
- **Managed invoices.** A package that keeps the payments itself bills with `managed`. Staff then cannot record, undo
  or void anything on it here; the package uses `api.settle`, `api.unsettle` and `api.pay`, and tells both sides.
- **Schedules.** The total may be split into instalments, each an amount or a percent with a due day; the last
  takes what rounding left, so they always add up. Payments fill instalments in the order they are due, or the one
  they name first. An instalment may be waived.
- **Payments say how sure the place is of them:** `reported` by the customer and `initiated` online do not
  count; `received`, `verified` and `reconciled` do; `failed` and `cancelled` do not. The place records money it
  received, confirms what a customer reported, verifies, reconciles or cancels.
- **Paying online.** Anyone with the link pays all or part by mobile money or card, through the payments package
  (purpose `billing.payment`); the payment follows the provider's answer.
- **Giving back what was paid online.** For other packages, `api.refundable` says what of an invoice's online
  payments may still go back, and `api.refund` sends it back through those payments, newest first. What was paid
  by hand cannot be sent back here. An invoice shows what went back: `refunded` on each online payment, and in
  total.
- **Reminders.** When an invoice is issued, jobs are planned to remind its customer a few days before each
  instalment is due (`billing.remind_days`, 3 by default) and to tell them and the person who issued it, once, the
  day after it was due.
- **What the place is owed:** `billing.summary` gives, by currency, what open invoices are owed, what of it is
  overdue, and what came in over 30 days.
- **Events** for other packages: `billing.invoice.issued`, `.voided`, `.paid` (with the `source_type` and
  `source_id` of what it billed), `billing.payment.changed`, `billing.instalment.due_soon` and `.overdue`.
- **Personal data:** a person's invoices and payments are exported; erasing takes their name and contact details
  off them, since invoices are the place's accounting records.

## Operations

| Audience | Operations |
| --- | --- |
| `manage` | `billing.invoice.list`, `.show`, `.create`, `.update`, `.delete`, `.issue`, `.void`; `billing.summary`; `billing.instalment.waive`; `billing.payment.record`, `.confirm`, `.verify`, `.reconcile`, `.cancel` |
| `manage`, as the customer | `billing.received.list`, `.show`, `.pay`, `.payment`, `.report` |
| `member` | `billing.invoice.mine`, `billing.invoice.view`, `billing.payment.report` |
| anyone | `billing.public.show`, `billing.public.pay`, `billing.public.payment` |
