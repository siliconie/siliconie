# siliconie-wallet

Money a person keeps on the platform. They top it up from their phone, and spend it anywhere payments are taken,
such as an invoice or a marketplace order, by choosing the way of paying `wallet`. Nobody's phone is asked then:
the money moves at once, or the payment fails because the wallet is short.

- **Where the money is.** Each wallet (one per person and currency) is an escrow named `wallet:<id>` in
  `payments`' ledger, held by the platform's root place. The ledger is the truth: `payments.ledger.check` covers every
  wallet, and a wallet's balance is read from it. Wallet keeps what a person reads: what moved their money, and their
  top-ups.
- **The platform must hold the money.** Wallets open once platform staff put the root place in custody
  (`payments.custody.set`); until then `wallet.top_up.start` answers `wallet_not_ready`. A place takes wallet payments
  only while the platform holds its money too: the money lands in its balance there, and is paid out to it from
  there. Anywhere else, `wallet` is not among the ways of paying.
- **Topping up.** `wallet.top_up.start` (an `amount`, a `currency`, the `phone` that pays) charges the phone
  through payments. Once the money comes it is set aside into the wallet, less any fee, and the person is told.
  `wallet.top_up.show` follows it. A wallet holds at most the root's setting `wallet.most_balance` (5,000,000 by
  default; 0: no limit), counting top-ups still on their way.
- **Paying.** Any package that takes payments through `payments.collect` with the person known (`person=`) takes the
  wallet as a way of paying, method `wallet`. In billing: `billing.public.pay` or `billing.received.pay` with
  `"method": "wallet"` and no phone, signed in. The wallet is locked while a payment is written, so two payments at
  the same moment can never spend the same money; the payments ledger refuses an overdraft as well.
- **Refunds** of a wallet payment go back into the wallet, and the person is told.
- **Reading.** `wallet.list` (balances), `wallet.statement` (newest first, with where the money was spent).
- **Staff.** `wallet.platform.wallets` and `wallet.platform.statement` for support; `wallet.platform.freeze` and
  `.unfreeze` (super administrator). A frozen wallet cannot top up or pay; refunds still come back.
- **No withdrawals** to a phone in this version.
- **Personal data.** A person's export has their wallets, movements and top-ups. A wallet holds money, so it is never
  erased: when the account closes the wallet is frozen, for staff to settle with the person.

Holding people's money (stored value) may need a Bank of Tanzania e-money licence or a licensed partner. Check
before wallets open for real money.

## Errors

`wallet_not_ready`, `wallet_over_limit`, `wallet_frozen`, `no_such_wallet`, `no_such_top_up`; a wallet payment that
cannot go fails with the detail `wallet_none`, `wallet_short` or `wallet_frozen`.
