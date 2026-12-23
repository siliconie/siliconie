# siliconie-testpay

A sandbox payment provider. Payments through it settle without moving money, so a shop can be paid, refund and pay
out without a provider's sandbox account. Install it beside `siliconie-payments`, which finds it as the payment
provider `testpay`: on every server for test payments (`test=True`, test gateway clients and `sk_test_` keys), and
on a development server for real payments too.

## What it does

It takes mobile money, card and bank payments in any currency: charges, payouts and refunds. The last three digits of the
number paid from (or paid to) choose what happens:

| Number ends in | What happens |
|---|---|
| `000` | refused at once, as for an unknown number |
| `111` | fails, as when the payer says no on their phone |
| `222` | never answered: the payment waits until it expires |
| anything else | succeeds |

## Safety

It is a sandbox provider: payments sends it test payments wherever `payments.sandbox` is on, and they never move
money, touch the ledger or the books. For real payments it is ready only while Django's `DEBUG` is on, and only
where the setting `testpay.enabled` is left on, so on a server with `DEBUG` off a real payment never ends here.

## Settings

| Setting | |
|---|---|
| `testpay.enabled` | take test payments here (default on) |
| `testpay.answer` | `now` (default): answered at once; `later`: at the first check, about a minute later, as a phone prompt would be |

Where other providers are set up too, the setting `payments.providers` chooses which one carries payments.
