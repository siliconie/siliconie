# siliconie-affiliates

Affiliate programs: people send buyers to a place and earn part of what those buyers pay.

- A place runs a **program**: its rate, how long a code counts after a buyer used it, how long a commission waits
  for returns, whether joining needs approval, and its terms.
- People **join** and get a code to share. A link with the code is counted when opened; once the buyer is signed
  in, the code **refers** them to the place for the program's window. The latest code wins, and a person's own
  code earns nothing.
- A referred buyer's **paid order** earns a commission on the goods, after discounts and without delivery. It
  waits out returns, shrinks with refunds, goes with a cancellation, and the place may refuse it with a reason.
- The place records **payouts**: everything ready in a currency is paid together. A refund after a payout is a
  negative adjustment the next payout nets off.

Commissions come from commerce's orders where commerce is installed.

## The platform's program on its fees

The platform's root may run its program on its own fees (`on_fees`), so people are rewarded for bringing businesses:

- Someone opens an affiliate's link and signs in, so the code refers them to the platform. If they then make a
  business (a top-level place: a workspace of their own, or a place directly under the platform's root) while the
  code counts, the business is **referred** to that affiliate for `earn_days` (365 by default).
- Every payment of the business, or of a place under it, that succeeds with a platform fee earns the affiliate their
  share of the fee, once per payment. It waits `hold_days` like any commission. Needs `payments`.
- Platform staff can say who referred a business that signed up without the link (`affiliates.place.refer`), and see
  every referred business (`affiliates.place.list`). Affiliates see how many businesses they brought.

## Paying into wallets

Where `wallet` is installed, a payout may go straight into the affiliate's wallet (`method: wallet`): out of the
place's balance, or out of the platform's fees on a fee program. With `to_wallet` on, every commission goes in by
itself once it may be paid. When it cannot (wallets not open yet, the wallet full, too little money to pay from),
nothing changes and the commission stays owed.
