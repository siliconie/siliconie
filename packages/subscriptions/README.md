# siliconie-subscriptions

Plans a place offers, people's subscriptions to them, each period's charge, limits on what a plan allows, codes
that give a plan, and Pay For Me for a plan.

## What it offers

- **Plans.**
  - A plan has a price for each period, in a currency that never changes.
  - A period is a number of days, weeks, months or years, counted by the calendar: a monthly plan started on 31 January
    next charges on the last day of February.
  - A plan may have a first trial (once per person and plan). A plan priced 0 is free.
  - What a plan shows: its features (what you get) and benefits (why it matters), up to four labels
    (`recommended`, `featured`, `popular`, `best_value`, `new`, `limited`, `enterprise`, `free`), a badge, an
    order, and a category.
  - A plan's `kind` is a tag other packages ask for, such as `gateway_api`.
  - A plan is for the place's members, or public to anyone.
  - Archiving a plan stops new subscriptions; those running go on. A new price is charged from each subscriber's
    next period.
- **Categories** group a place's plans, such as Membership or Classes.
- **Parameters.** A plan's limits and entitlements:
  - a counted number, such as 10,000 API calls, either a running total or back to 0 each period;
  - a yes or no, such as an own domain;
  - a text.

  A number's limit is either hard (refuse what would pass it) or soft (allow it, and say it is exceeded). Each
  subscription copies its plan's parameters when it starts, so changing the plan reaches only new subscribers.
- **Credit and charges.**
  - Money a person pays a place for its plans first becomes their credit with that place, in that currency.
  - Each period's charge is taken from that credit. A charge names its subscription and period, so a job that
    runs twice charges once.
  - A charge the credit cannot cover makes the subscription past due, which still grants access. The charge is
    tried again after `subscriptions.retry_days`, and the subscription is canceled after
    `subscriptions.max_failures` failed tries in a row.
  - When the subscription knows the mobile number that paid it, the subscriber is also asked on that number to
    pay what is missing (`subscriptions.ask_to_pay`).
  - Adding credit charges what is past due at once.
- **Checkout.**
  - Subscribing, paying what is due, and adding credit each ask the payer for what their credit lacks. The payer
    pays by mobile money or card, through payments, in the plan's place.
  - Once the payment succeeds, the money becomes the payer's credit and the checkout completes. If it can't
    complete (for example, they subscribed meanwhile), the money stays their credit.
  - A trial, a free plan, or enough credit subscribes at once.
- **Ending.**
  - A subscriber may cancel now, or at the end of the paid period, and take back the latter.
  - Nothing is given back for the part of a period not used.
- **Managers' tools.**
  - An overview: each plan's subscribers by status, recurring income a month, and income in all and over 30 days.
  - Income over any number of days: by plan, by category and by day.
  - The subscribers, and one subscription's charges, usage and history.
  - Actions on one subscription: cancel it now or at the period's end, take that back, give days, retry a charge,
    or keep a note. Each action is kept in the subscription's history.
  - Giving someone credit.
- **Codes.** A code gives a plan without charge until its end day, then ends by itself. It may have a start day
  and a number of uses, and each person uses it once. Codes are unique across the platform.
  A plan whose `visibility` is `code` is given only that way: it is in no catalogue and nobody can subscribe to it,
  which matters for a free plan (since 0.1.4).
- **Pay For Me.**
  - A person asks others to pay a plan's price through PayLink, where the place takes Pay For Me.
  - When the request is funded, what it collected becomes the requester's credit and they are subscribed.
  - If the request closes without its goal, everyone who paid is refunded.
- **Notifications.** Subscribers are told when a subscription starts or renews, when a charge fails, and when it
  ends (types `subscriptions.started`, `.renewed`, `.payment_failed`, `.canceled`).
- **Events.** `subscriptions.subscription.started`, `.renewed`, `.payment_failed` and `.canceled`.
- **For other packages.** `siliconie.subscriptions.interface.api` answers:
  - whether someone has a live subscription (to a plan, to a plan of a kind, or any);
  - what a subscription gives for a key.

  It also checks, counts (`consume`) and gives back (`release`) what is used.

## Roles

| Role | Audience | May |
|---|---|---|
| Owner | manage | everything in the place |
| Manager | manage | see plans, subscribers and income |
| Everyone signed in | member | subscribe, pay, add credit, cancel their own, redeem codes, ask with Pay For Me |
| Treasurer | platform | see every place's plans, subscribers and income |

## Operations

| Operation | |
|---|---|
| `subscriptions.category.list`, `.create`, `.update` | a place's categories (`manage`) |
| `subscriptions.plan.list`, `.show`, `.create`, `.update`, `.archive`, `.restore` | its plans |
| `subscriptions.parameter.add`, `.update`, `.remove` | a plan's parameters |
| `subscriptions.overview`, `subscriptions.revenue` | what its plans bring |
| `subscriptions.subscriber.list`, `subscriptions.subscription.show`, `subscriptions.person.show` | its subscribers |
| `subscriptions.subscription.cancel`, `.resume`, `.grant`, `.retry`, `.note` | acting on one subscription |
| `subscriptions.credit.give` | giving someone credit |
| `subscriptions.code.list`, `.create`, `.update` | codes |
| `subscriptions.catalog.show` | a place's plans for the person asking (`member`, at the root) |
| `subscriptions.subscribe`, `subscriptions.pay`, `subscriptions.credit.add`, `subscriptions.checkout.show` | paying |
| `subscriptions.mine`, `subscriptions.usage.show`, `subscriptions.credit.history` | one's own |
| `subscriptions.cancel`, `subscriptions.resume` | ending one's own |
| `subscriptions.code.preview`, `subscriptions.code.redeem` | codes |
| `subscriptions.pfm.ask` | Pay For Me for a plan |
| `subscriptions.public.plans` | public plans, for anyone |
| `subscriptions.platform.overview`, `.subscribers`, `.subscription` | across the platform (`platform`) |

## Settings

| Setting | Default | |
|---|---|---|
| `subscriptions.retry_days` | 3 | days between tries of a charge the credit could not cover; a plan with a shorter period in days is tried again after that period |
| `subscriptions.max_failures` | 3 | failed tries in a row before a subscription is canceled |
| `subscriptions.ask_to_pay` | on | ask a past-due subscriber to pay on the mobile number that paid before |

## Coming from services.halasoftware.com

Everything the old `core.subscription` capability did is here. A few things changed:

| The old code | Here |
|---|---|
| Plans with monthly or yearly billing, by 30 or 365 days | days, weeks, months or years, up to 12 of them, by the calendar |
| Plan presentation in a separate record | part of the plan |
| Visibility `container` | `members`, checked against the place's members |
| A `subscription_balance` ledger account per subscriber, billed by ledger transfer | credit with each place, kept by this package; the money is the place's once paid |
| A payout wallet per plan | the plan's place |
| Top-ups (options, route, start, status, authorize) | `subscriptions.credit.add`, through payments, which picks the provider; card checkout is the provider's page |
| Checkout and its sweep command | `subscriptions.subscribe` and `.pay`, completed by payments' events |
| A billing cron command | a job per subscription at its period's end |
| `BillingUnavailableError`: Payment down | not needed: charges come from credit this package keeps |
| Parameter definitions, snapshots, check, consume, release | the same, through `interface.api` |
| Subscriber management, revenue, notes, grant days, retry | the same |
| NovaJenga training codes (`NJ-`, `NJE-`) | codes any place makes for any of its plans |
| Pay For Me section `subscription` | `subscriptions.pfm.ask`, through PayLink's API |
| Platform admin summary and history | `subscriptions.platform.*` |
| Platform users admin, NovaJenga seed commands | not here: identity and the apps cover users; seeds belong to an app |
| Charging when a subscriber did not confirm: none | asking again on the number that paid, when a charge falls short |

The old `core.billing` capability (invoices with lines, taxes, installments and manual payments) is a different
thing. It isn't part of this package.
