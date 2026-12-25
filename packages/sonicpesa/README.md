# siliconie-sonicpesa

SonicPesa as a payment provider for `payments`, next to Selcom, AzamPay and the others.

A place with a SonicPesa business sets its Business ID (`sonicpesa.business`) and puts its API key in the secret
`sonicpesa/api_key`. SonicPesa is then one of the providers the place's rules can choose, for any purpose:

- **Mobile money** charges (a prompt on the payer's phone), **payouts** to mobile money, and **refunds**.
- SonicPesa picks its own provider for each payment behind its API.
- Each request carries payments' own id as its reference and as an idempotency key, so a retry never pays twice.
- **Callbacks** go to `https://<your API>/hooks/payments.sonicpesa` (set it as the callback URL on SonicPesa's
  Developers page). A callback is never believed by itself: payments asks SonicPesa how the transaction stands.
- A test key (`sk_test_...`) works the same way and moves no money.
