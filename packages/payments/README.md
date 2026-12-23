# siliconie-payments

Payments for Siliconie: a place asks people to pay it, sends money out, and gives money back. Other packages take
money for their own records too (an invoice, a school fee). Payments keeps each payment's record and what became
of it; the money moves through a **provider**.

Payments moves no money itself. Providers are separate packages, such as `siliconie-azampay`, or a card
processor's or bank's own package. Payments finds every one installed and sends each payment to the first one
ready that takes it. It also takes each provider's answers, and settles every payment once.

## What it offers

- **Money in, out and back.** A *charge* asks someone to pay: their provider asks them to confirm, such as by a
  prompt on their phone. A *payout* sends money to someone. A *refund* gives back part or all of a charge that
  succeeded, never more than is left. Money already on its way back counts as given until it fails.
- **Refunds without a refund API.** A provider that can refund (`refunds = True`) does it itself. For one that
  cannot, such as AzamPay, the refund is paid out to the account that paid, preferably through the same provider.
- **Answers, checks and waiting.** Most providers answer later. A payment waits as `sent` until the provider's
  callback, at `/hooks/payments.<provider>`, settles it. A job meanwhile asks the provider, less and less often,
  and marks the payment `expired` once the wait is over: an hour for a charge, two days for a payout or refund. A
  late answer still settles it. Each payment settles once, however often its provider answers.
- **Events.** `payments.payment.succeeded` and `payments.payment.failed` carry the payment's id, kind, amount,
  currency, and the `purpose` and `reference` a package gave it. A package listens for its own purpose; finance
  books every payment.
- **Routing.** A payment goes to the first ready provider that takes its method (`mobile_money`, `bank`, `card`),
  currency and network, in the order the setting `payments.providers` gives, such as `["azampay"]`. A place may
  set its own order, and use its own account with a provider. Empty: every provider installed. `payments.currency`
  (`TZS` unless changed) is the currency when none is given. Changing either needs `payments.limits`.
- **Provider rules.** Staff can choose providers by what a payment is for (`payments.platform.routes.set`): each
  rule names a purpose (`pos.sale`, a package such as `pos`, or `*`), a kind (`charge`, `payout`, `refund` or `*`)
  and a method (`mobile_money`, `card`, `bank`, `wallet` or `*`), and the providers to try in order. The most
  specific matching rule wins; a business's own rules come before the platform's, and with no rule the order above
  holds. Rules are kept in the setting `payments.routes`, the platform's on the platform container.
- **Amounts.** Decimals with at most two places, written as text in answers and events, such as `"2000.50"`.
- **For other packages.** `siliconie.payments.interface.api` offers `collect`, `pay_out`, `refund`, `payment` and
  `check`, for a `purpose` the package owns, such as `school.fee`. The package checks its own permissions first.
- **Personal data.** A person's export lists the payments they made or received. A place must keep its payments as
  records, so closing an account forgets the person and hides their number, but keeps the amounts and dates.

## Test payments

A payment made with `test=True` (`api.collect`, `api.pay_out`, or `test` in the place's operations) moves no
money. It goes only to a **sandbox provider** (`Provider.sandbox = True`, such as testpay), whatever the provider
rules say, on any server, where the place leaves `payments.sandbox` on. It has no fee, never touches the ledger or
the books, is not counted in totals, and is listed apart (`payments.place.list {"test": true}`). Its events carry
`test: true`; a refund of a test charge is a test refund. A sandbox provider never carries a real payment unless
its own `ready` says so (testpay only on a development server).

**Gates.** A package that decides whether a place may move real money yet, such as only once it is verified,
registers a `payments.gate` plug-in (`interface.providers.Gate`). A real charge or payout is refused with
`live_payments_locked` while any gate says no; test payments and refunds are not held back. `api.live_allowed`
asks the gates.

## The ledger: holding places' money

By default each place's money goes straight through its providers and the platform keeps no balance. When the
platform collects for places with its own provider accounts, as an aggregator does, platform staff put a place
in custody (`payments.custody.set`). From then on:

- a charge that succeeds credits the place's balance, and the provider's float goes up by as much;
- a payout or refund is taken from the balance before it is sent, and refused if the balance or the provider's
  float is short; if it fails, the money returns to the balance;
- a charge for a place whose balance is frozen lands in suspense, until staff release it.

Every movement is a double-entry posting whose lines add up to zero, written once under its key. Staff record
float they put in or took out at a provider, or moved between providers (one posting per reference, such as a
deposit slip's number), move money between balances (such as a fee), and reverse what they posted.
`payments.ledger.check` reports any posting that does not add up and any balance that differs from its lines.

Another package may set a place's money aside under a name of its own (`api.set_aside`, `api.put_aside`, `api.let_go`,
`api.move_aside`): it stays in an escrow account, out of the place's balance, until the package lets it go, as
PayLink does for Pay For Me's contributions until the goal is met.

A provider may keep its money in such escrows instead of at an outside service (`Provider.escrow = True`), as
`siliconie-wallet` does: its `collect` answers the escrow's name as `provider_ref`, and payments takes the charge
from that escrow into the place's balance, and puts refunds back into it. Such a provider works only for places
in custody. `Charge.person` tells a provider who pays, when the package that asked knows them; the method `wallet`
needs no account number.

### Fees

While the platform holds a place's money it can take a fee for moving it. A fee rule (`payments.fee.set`) is
for collections or payouts, and may narrow itself to a provider (such as `azampay`), a method, a currency and a
place (a negotiated rate). It costs a percentage plus a flat amount, kept between an optional least and most.
The most specific rule that matches wins: a place's own first, then a provider's, a method's, a currency's.
With no rule, moving money is free.

- A collection's fee comes out of what the place is credited.
- A payout's fee comes out of what the place asked to send: the payment's `amount` is what is sent and `fee`
  what the platform kept. If the payout fails, the fee goes back to the place with the rest.
- `payments.fee.quote` tells a place what an amount would cost before it moves it.

## Writing a provider

A provider is a package with a plug-in of `payments.provider`; see `siliconie.payments.interface.providers`:

```python
from siliconie.kernel import plugin
from siliconie.payments.interface.providers import Declined, NotSetUp, Outcome, Provider, Started

@plugin("my_pay")
class MyPay(Provider):
    label = "My Pay"
    methods = ("mobile_money",)      # empty: any
    currencies = ("TZS",)            # empty: any
    networks = ("Airtel", "Tigo")    # empty: any, or not asked
    payouts = True                   # it can send money
    refunds = False                  # it cannot refund: refunds become payouts
    callbacks = True                 # its service calls /hooks/payments.my_pay

    def ready(self, ctx): ...                 # credentials here? ctx is in the payment's place
    def ready_for(self, ctx, method): ...     # optional: such as cards only once a place turned them on
    def collect(self, ctx, charge): ...       # send charge.id as your reference; Started(provider_ref=…)
    def pay_out(self, ctx, payout): ...
    def check(self, ctx, payment): ...        # an Outcome, or None when the service cannot tell yet
    def receive(self, ctx, incoming): ...     # check it is genuine, then [Outcome(succeeded=…, id=…)]
```

A service whose payer pays on a page of its own, such as a card checkout, answers
`Started(provider_ref=…, next_url="https://…")`: payments give the payment's `next_url` to whoever asked for it,
to send the payer there, and the charge's `return_url` is where the page sends them back. The charge's `payer`
holds what the payer told about themselves for such a page (name, email, phone, address, city, region, postcode,
country); it is passed on, never kept. A card payment's `account` is the payer's email or phone: card numbers
never reach the platform.

A callback the provider cannot check as genuine (it carries no signature) is answered with
`Outcome(…, confirmed=False)`: payments then ask the provider's `check` rather than believe it.

Raise `NotSetUp` without credentials, `Declined("why")` for a payment the service will never take, and anything
else for a failure worth trying again.

## Operations

| Operation | Who |
|---|---|
| `payments.payment.list`, `.show` | everyone signed in, for the payments they made or received |
| `payments.place.list`, `.show`, `.check` | a place's owners and managers |
| `payments.place.collect` | owners and managers |
| `payments.place.pay_out`, `.refund` | owners |
| `payments.provider.list` | platform staff |
| `payments.platform.list`, `.show`, `.report` | platform staff (the treasurer role): every place's payments, one in full with its postings, and a report of what came and went and what waits |
| `payments.platform.check`, `.refund`, `.try` | platform staff (the treasurer role): ask a provider again, give money back for a place, and a small test payment into the platform's own place |
| `payments.balance.show`, `.statement`, `payments.fee.quote` | a place's owners and managers |
| `payments.custody.*`, `payments.ledger.*`, `payments.float.*`, `payments.fee.*`, `payments.suspense.release` | platform staff (the treasurer role) |
