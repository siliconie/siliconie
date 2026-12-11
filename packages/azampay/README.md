# siliconie-azampay

AzamPay for Siliconie payments: mobile money in Tanzania. It takes payments from Airtel, Tigo (Yas), Halopesa,
Azampesa and M-Pesa wallets, and pays out to mobile wallets. Install it beside `siliconie-payments`, which finds it
as the payment provider `azampay`.

It follows AzamPay's API reference for Tanzania (v1, at developerdocs.azampay.co.tz).

## What it does

- **Charges.** A charge goes to AzamPay's mobile money checkout, `/azampay/mno/checkout`, with the payment's id
  as `externalId`. The payer confirms on their phone. When no network is given, the number's prefix tells it
  (071 is Tigo, 068 Airtel, 075 M-Pesa…). Names people use also work: Vodacom, Yas, Halotel.
- **Payouts and refunds.** A payout goes to AzamPay's disbursement, `/api/v1/azampay/disburse`, from the account
  set in `azampay.payout_account`. Without one, payouts fail as `not_set_up`. AzamPay has no refund API, so a
  refund is paid out to the number that paid. A payout's state can be asked
  (`/api/v1/azampay/transactionstatus`); a charge's only comes by callback.
- **Bank payouts.** A payout with method `bank` goes to a bank account: its network is the bank as AzamPay names
  it (see `azampay.bank.list`), its account the account number, and the payee's name is required. It uses its
  own transfer type, `azampay.bank_transfer_type`; without one, bank payouts fail as `not_set_up`. AzamPay takes
  no bank (or card) charges here: collecting from a bank needs the payer's OTP, which payments does not ask for
  yet.
- **Checksum.** When AzamPay asks for one, set `azampay.checksum_fields` to the fields it gave, in its order, and
  `azampay.checksum_key` to its public key (a PEM, or its base64 body as emailed). Every payout then carries
  `checksum`: Base64(RSA-PKCS#1 v1.5(SHA-512(the fields' values joined by `azampay.checksum_separator`))).
- **For a place** (the `manage` audience): `azampay.bank.list` (the banks, kept a day), `azampay.account.lookup`
  (the name on an account before money goes to it) and `azampay.balance.show` (what the account holds for
  payouts; owners only).
- **Callbacks** come in at `/hooks/payments.azampay`; give AzamPay that address (in its sandbox portal, and to its
  team for production). A checkout callback is believed when:
  - its RSA `signature` checks out with AzamPay's public key: set in `azampay.public_key`, or else fetched from
    AzamPay and kept for a day; or
  - it carries what the platform set: the secret `azampay/callback_token` as `?token=` in the address, and the
    user and password AzamPay was given (`azampay.callback_user`, secret `azampay/callback_password`).

  With neither, it is refused. A payout callback is not signed, so it is never believed by itself: it only makes
  payments ask AzamPay for the payout's state.
- **Tokens** are fetched with the app's name, client id and secret, and kept until shortly before they expire.
  Secrets, tokens and numbers are never logged.

## Setting it up

Every setting is for a place, so a place may take payments into its own AzamPay account; the callback checks
are the platform's.

| Setting | |
|---|---|
| `azampay.app_name`, `azampay.client_id` | the app in AzamPay's portal |
| secret `azampay/client_secret` | its client secret (`kernel.secrets.set`) |
| secret `azampay/api_key` | the API key AzamPay issued at onboarding, if any (sent as `X-API-Key`) |
| `azampay.auth_url`, `.checkout_url`, `.disbursement_url` | AzamPay's sandbox until you set the live ones AzamPay gives after KYC |
| `azampay.number_format` | `international` (255712345678, the default) or `local` (0712345678) |
| `azampay.payout_account`, `.payout_name`, `.payout_bank`, `.transfer_type` | where payouts come from |
| `azampay.bank_transfer_type` | the transfer type for bank payouts; empty: no bank payouts |
| `azampay.checksum_key`, `.checksum_fields`, `.checksum_separator` | the payout checksum, when AzamPay asks for one |

## Not yet confirmed with AzamPay

AzamPay's reference leaves these open; check them in its sandbox before going live:

- the live addresses of its three servers;
- whether checkout wants numbers as 255… or 0… (`azampay.number_format`);
- the fields of the disbursement `checksum`, which AzamPay gives on request, and the transfer types it expects;
- the shapes of its bank list, name lookup and balance answers: this package reads the usual field names
  (`bankName`, `name`, `balance`) and shows nothing it cannot read;
- how its payout status answer says success. This package reads `status` or `transactionStatus` as `success` or
  `failure`, and treats anything else as still in process;
- the signature covers the references, not the status. A callback token is the stronger check: set one.
