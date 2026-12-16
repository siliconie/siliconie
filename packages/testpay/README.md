# siliconie-testpay

A payment provider for development. Payments through it settle without moving money, so a shop can be paid, refund
and pay out on a local server without a provider's sandbox account. Install it beside `siliconie-payments`, which
finds it as the payment provider `testpay`, **in development only**.

## What it does

It takes mobile money and bank payments in any currency: charges, payouts and refunds. The last three digits of the
number paid from (or paid to) choose what happens:

| Number ends in | What happens |
|---|---|
| `000` | refused at once, as for an unknown number |
| `111` | fails, as when the payer says no on their phone |
| `222` | never answered: the payment waits until it expires |
| anything else | succeeds |

## Safety

It is ready only while Django's `DEBUG` is on, and only where the setting `testpay.enabled` is left on. A server
with `DEBUG` off never sends a payment to it, even if it is installed, so a real payment never ends here. Keep it
out of production settings anyway.

## Settings

| Setting | |
|---|---|
| `testpay.enabled` | take test payments here (default on) |
| `testpay.answer` | `now` (default): answered at once; `later`: at the first check, about a minute later, as a phone prompt would be |

Where other providers are set up too, the setting `payments.providers` chooses which one carries payments.
