# siliconie-flutterwave

Flutterwave for Siliconie payments, through Flutterwave's v4 API: mobile money in Tanzania and in the other
countries Flutterwave serves. Install it beside `siliconie-payments`, which finds it as the payment provider
`flutterwave`.

## What it does

- **Tokens** come from OAuth2 client credentials and are kept until a minute before they expire.
- **Charges** follow v4's general flow: a customer (`/customers`), a mobile money payment method
  (`/payment-methods`) and the charge (`/charges`) with the payment's id as `reference`. Each write carries an
  `X-Idempotency-Key`, so asking again never charges twice. Tanzanian networks are sent as Flutterwave names them
  (Vodacom is `VODAFONE`, Halotel `HALOPESA`); the number's prefix tells the network when none is given. Another
  country's number is given with `+` and its code, with its network.
- **Payouts** are direct transfers (`/direct-transfers`) to mobile wallets, only when `flutterwave.payouts` is on.
  Refunds are paid out to the number that paid.
- **Checks** fetch the charge or transfer by Flutterwave's id.
- **Webhooks** come in at `/hooks/payments.flutterwave` and are believed only when the `flutterwave-signature`
  header is the HMAC-SHA256 of the raw body with the secret hash (secret `flutterwave/webhook_secret`).
- **Cards** go through Flutterwave's hosted checkout once `flutterwave.cards` is on, so card numbers never reach
  the platform. Flutterwave's v4 documentation serves it from the v3 API with the account's secret key:
  `POST /v3/payments`, cards only, under the payment's id as `tx_ref`. Its `data.link` is the page the payer pays
  on (the payment's `next_url`); they come back to the charge's `return_url`. A card payer needs an email.
  Flutterwave's id for the payment comes in its `charge.completed` webhook, which carries the secret hash as
  `verif-hash`. That webhook is never believed: payments keep the id and verify the payment at
  `/v3/transactions/{id}/verify`, and it succeeds only when its status, `tx_ref`, currency and full amount match.
  Without the webhook a card payment cannot be checked, and expires.

## Setting it up

| Setting | |
|---|---|
| `flutterwave.client_id`, secret `flutterwave/client_secret` | the v4 API credentials |
| `flutterwave.base_url`, `.token_url` | the sandbox and its token address by default |
| `flutterwave.currencies` | the currencies taken, such as `TZS,KES` |
| `flutterwave.payouts` | send payouts through Flutterwave (off) |
| `flutterwave.email_domain`, `.redirect_url` | the made-up payer email's domain; where a payer returns |
| secret `flutterwave/webhook_secret` (platform) | the secret hash set in Flutterwave's dashboard |
| `flutterwave.cards`, secret `flutterwave/secret_key` | take cards on the hosted checkout (off), with the account's secret key |
| `flutterwave.standard_url`, `.checkout_minutes` | the v3 API (`https://api.flutterwave.com`); how long the card page stays open (60) |

## Not yet confirmed with Flutterwave

- the live API address and the token address for your account;
- the direct transfer's body for mobile money, and its webhook: payouts stay off until confirmed;
- the hosted checkout's customer phone field (both `phonenumber` and `phone_number` are sent), whether
  `payment_options` `card` keeps the page to cards, and whether hosted checkout payments also send v4 webhooks.
