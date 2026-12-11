# siliconie-vodacom

Vodacom M-Pesa for Siliconie payments, through the M-Pesa OpenAPI (market `vodacomTZN`). Install it beside
`siliconie-payments`, which finds it as the payment provider `vodacom`.

## What it does

- **Sessions.** The API key is encrypted with Vodacom's public key (RSA, PKCS#1 v1.5) to get a session
  (`getSession/`). The session is kept for 55 minutes, encrypted the same way as every call's bearer, and fetched
  again once if M-Pesa no longer takes it.
- **Charges** are C2B single-stage payments (`c2bPayment/singleStage/`) with the payment's id as
  `input_ThirdPartyConversationID`; the payer confirms with their PIN. A refusal (such as `INS-2006`, insufficient
  balance) fails the payment with M-Pesa's words. An unclear answer (`INS-1`, `INS-9`, `INS-16`, `INS-23`, a
  time-out or a 5xx) leaves it `sent` for the check to settle.
- **Payouts** are B2C payments (`b2cPayment/`) from `vodacom.payout_shortcode`; without one, payouts fail as
  `not_set_up`. Refunds are paid out to the number that paid.
- **Checks** ask `queryTransactionStatus/` by M-Pesa's transaction id. A reversed payment counts as failed.
- **Callbacks** come in at `/hooks/payments.vodacom`. They are not signed, so one only makes payments ask M-Pesa.
  Set the secret `vodacom/callback_token` and give the callback address with `?token=`.

## Setting it up

| Setting | |
|---|---|
| secret `vodacom/api_key` | the API key from the OpenAPI portal |
| `vodacom.public_key` | Vodacom's public key from the portal (PEM, or the bare base64 it shows) |
| `vodacom.shortcode` | the service provider code payments are taken into |
| `vodacom.payout_shortcode` | the B2C shortcode payouts come from; empty: no payouts |
| `vodacom.environment` | `sandbox` (default) or `live` |
| `vodacom.market`, `.country`, `.origin`, `.host` | `vodacomTZN`, `TZN`, `*` and the OpenAPI host |

## Not yet confirmed with Vodacom

- that a C2B answered `INS-0` is final (it is treated as taken, and confirmed by the check);
- the callback's body and how its address is registered for the app;
- reversals, which this package does not use yet.
