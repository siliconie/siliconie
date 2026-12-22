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
- **Reading.** `wallet.list` (balances), `wallet.statement` (newest first, with where the money was spent and who
  it was sent to or came from). Kinds: `top_up`, `payment`, `refund`, `sent`, `received`, `withdrawal`, `returned`.
- **Staff.** `wallet.platform.wallets` and `wallet.platform.statement` for support; `wallet.platform.freeze` and
  `.unfreeze` (super administrator). A frozen wallet cannot top up or pay; refunds still come back.
- **Sending to another person.** `wallet.send` (`to`: their phone number such as +255712345678, email address or
  `@handle`; an `amount`, a `currency`, an optional `note`) moves the money from one wallet's escrow to the other's at
  once. Only proved phone numbers and email addresses count. `wallet.send.check` answers whose name `to` reaches, to
  make sure first. The receiver is told, with the note. Neither wallet may be frozen; the receiver's wallet may not
  go over `wallet.most_balance`; one send is at most `wallet.most_send` (1,000,000 by default; 0: no limit). The
  two wallets are locked in the same order every time, so two people sending to each other at once cannot block.
- **Withdrawing to a phone.** `wallet.withdrawal.start` (an `amount`, a `currency`, the `phone`) pays out to a phone
  number the person proved is theirs, and to no other: someone who took over an account cannot send its money to
  their own phone. The money leaves the wallet at once and goes out as a payout of the root place, purpose
  `wallet.withdrawal`, so the platform's payout provider and float must be set up; the payout fee, if any, comes off
  what the phone gets. If the payout fails, the money comes back into the wallet and the person is told.
  `wallet.withdrawal.show` follows it. At most `wallet.most_send` at once.
- **Personal data.** A person's export has their wallets, movements and top-ups. A wallet holds money, so it is never
  erased: when the account closes the wallet is frozen, for staff to settle with the person.

Holding people's money (stored value) may need a Bank of Tanzania e-money licence or a licensed partner. Check
before wallets open for real money.

## Errors

`wallet_not_ready`, `wallet_over_limit`, `wallet_frozen`, `no_such_wallet`, `no_such_top_up`, `no_such_withdrawal`,
`no_such_recipient`, `not_to_yourself`, `not_your_phone`, `wallet_send_over_limit`, `wallet_recipient_frozen`,
`wallet_recipient_over_limit`; a wallet payment that
cannot go fails with the detail `wallet_none`, `wallet_short` or `wallet_frozen`.
