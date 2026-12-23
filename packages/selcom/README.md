# siliconie-selcom

Selcom for Siliconie payments: mobile money in Tanzania (M-Pesa, Airtel, Tigo/Mixx, Halopesa). Install it beside
`siliconie-payments`, which finds it as the payment provider `selcom`.

## What it does

- **Charges.** A charge is a minimal Selcom order (`/v1/checkout/create-order-minimal`) under the payment's id,
  then a push to the payer's wallet (`/v1/checkout/wallet-payment`), as SonicPesa's PHP backend did in
  production: the payer confirms on their phone. Like Selcom's own client, both sign every field they send. When the push gets no clear answer the payment stays `sent`, because the
  prompt may have gone out; the check settles it.
- **Cards**, once `selcom.cards` is on: a card charge is an order for cards only (payment method `CARD`), with
  the payer's billing details, since Selcom refuses cards without them. The payer pays on Selcom's own page, the
  order's `payment_gateway_url`, which payments answer as the payment's `next_url`; Selcom sends them back to the
  charge's `return_url`. No card number ever reaches the platform. The order's state settles it, as for mobile
  money. The payer's `name`, `phone`, `address` and `city` are needed; the region is the city and the postcode
  `00000` unless they say, and the country Tanzania.
- **Signing.** Every request is signed as Selcom's API asks: HMAC-SHA256 with the API secret over the timestamp
  and the signed fields, in the `Digest` header.
- **Checks.** A charge's state is asked at `/v1/checkout/order-status`. An order Selcom calls paid for another
  amount than the payment is never believed: the payment stays waiting and the error is logged for staff.
- **Callbacks** come in at `/hooks/payments.selcom`. Selcom does not sign them, so one is never believed: it only
  makes payments ask Selcom for the order's state. Set the secret `selcom/callback_token` and give Selcom the
  address with `?token=` so others cannot even trigger that.
- **Payouts** go through Selcom's wallet cash-in (`/v1/walletcashin/process`) only when `selcom.payouts` is on
  and the vendor's PIN is stored: the network's utility code (from the number, or the network given), the
  number as its reference, signed over `transid,utilitycode,utilityref,amount,vendor,pin`. Their state is asked
  at `/v1/walletcashin/query`; only a clear success settles one, so a payout is never wrongly called failed and
  paid back while the money went out. Selcom has no refund API, so a refund is paid out to the number that paid.

## Setting it up

| Setting | |
|---|---|
| `selcom.vendor` | the vendor (till) number |
| secrets `selcom/api_key`, `selcom/api_secret` | the API key and secret (`kernel.secrets.set`) |
| `selcom.base_url` | Selcom's gateway; the live one by default |
| `selcom.payouts` | send payouts through Selcom (off) |
| secret `selcom/vendor_pin` | the vendor's PIN, which payouts carry |
| `selcom.cash_in_codes` | each network's cash-in code; empty: `Mpesa=VMCASHIN, Airtel=AMCASHIN, Tigo=TPCASHIN, Halopesa=HPCASHIN` |
| `selcom.return_url` | where a mobile money order sends the payer back, when the payment does not say |
| `selcom.cards` | take cards on Selcom's checkout page (off): ask Selcom to turn cards on for the vendor first |
| `selcom.checkout_minutes` | how long the card page stays open (60) |
| `selcom.email_domain` | the domain of the email made up for each payer (Selcom keeps one customer per email) |
| `selcom.webhook_url` (platform) | `https://<your API>/hooks/payments.selcom?token=…`, sent with every order |

## Not yet confirmed with Selcom

- each network's wallet cash-in utility code for the vendor: the defaults are Selcom's usual ones, and payouts
  stay off until Selcom confirms them;
- the test gateway's address, which Selcom gives at onboarding;
- whether `payment_gateway_url` comes base64 or plain (both are read), and which billing fields cards need
  beyond those sent.
