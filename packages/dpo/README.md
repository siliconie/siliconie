# siliconie-dpo

DPO Pay (3G Direct Pay) for Siliconie payments: cards on DPO's own page, and mobile money prompts in the countries
DPO serves. Install it beside `siliconie-payments`, which finds it as the payment provider `dpo`.

## What it does

- **Opening a payment:** `createToken` under the payment's id (`CompanyRef` `sp<id>`), with the amount, currency,
  the payer's name and email, and where DPO sends them back. DPO answers a `TransToken`.
- **Cards:** the payer pays on DPO's page (`payv2.php?ID=<token>`), the payment's `next_url`. Card numbers never
  reach the platform.
- **Mobile money** (when `dpo.mobile` is on): `chargeTokenMobile` pushes a prompt to the payer's phone. The number
  is given with its country code (a local `07…` number is taken as `dpo.country`), and the network must be named,
  as DPO names it.
- **Checks:** `verifyToken` tells how it went: `000` paid, `900` not yet, `901`-`904` declined, cancelled or
  expired. A payment DPO says was paid for another amount or currency is never believed: it stays waiting, for
  staff.
- **Notices** come in at `/hooks/payments.dpo` (DPO's redirect, or its server notice when set in DPO's portal), as
  a query, a form, JSON or XML. DPO does not sign them, so one only names the payment and payments ask DPO.
- **Not offered:** payouts and refunds, which DPO's API3G does not do for these accounts.

## Setting it up

| Setting | |
|---|---|
| secret `dpo/company_token` | the company token DPO issued |
| `dpo.service_type` | the service type number DPO gave |
| `dpo.currencies` | the currencies taken here, such as `TZS,USD` (`TZS`) |
| `dpo.mobile`, `dpo.country` | push mobile money prompts (off); the country of local numbers (`TZ`) |
| `dpo.base_url`, `dpo.pay_url` | DPO's API and payment page (live by default) |
| `dpo.redirect_url`, `dpo.checkout_minutes` | where a payer returns when the payment does not say; how long the page stays open (60) |
