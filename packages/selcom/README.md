# siliconie-selcom

Selcom for Siliconie payments: mobile money in Tanzania (M-Pesa, Airtel, Tigo/Mixx, Halopesa). Install it beside
`siliconie-payments`, which finds it as the payment provider `selcom`.

## What it does

- **Charges.** A charge is a Selcom checkout order (`/v1/checkout/create-order`, payment method
  `MOBILEMONEYPULL`) under the payment's id, then a push to the payer's wallet (`/v1/checkout/wallet-payment`):
  the payer confirms on their phone. When the push gets no clear answer the payment stays `sent`, because the
  prompt may have gone out; the check settles it.
- **Signing.** Every request is signed as Selcom's API asks: HMAC-SHA256 with the API secret over the timestamp
  and the signed fields, in the `Digest` header.
- **Checks.** A charge's state is asked at `/v1/checkout/order-status`.
- **Callbacks** come in at `/hooks/payments.selcom`. Selcom does not sign them, so one is never believed: it only
  makes payments ask Selcom for the order's state. Set the secret `selcom/callback_token` and give Selcom the
  address with `?token=` so others cannot even trigger that.
- **Payouts** go through Selcom's wallet cash-in (`/v1/walletcashin/process`) only when `selcom.payouts` is on.
  Selcom has no refund API, so a refund is paid out to the number that paid.

## Setting it up

| Setting | |
|---|---|
| `selcom.vendor` | the vendor (till) number |
| secrets `selcom/api_key`, `selcom/api_secret` | the API key and secret (`kernel.secrets.set`) |
| `selcom.base_url` | Selcom's gateway; the live one by default |
| `selcom.payouts` | send payouts through Selcom (off) |
| `selcom.email_domain` | the domain of the email made up for each payer (Selcom keeps one customer per email) |
| `selcom.webhook_url` (platform) | `https://<your API>/hooks/payments.selcom?token=…`, sent with every order |

## Not yet confirmed with Selcom

- the wallet cash-in request's fields, and how a payout's state can be asked: payouts stay off until confirmed;
- the test gateway's address, which Selcom gives at onboarding.
