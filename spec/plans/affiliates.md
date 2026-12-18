# Affiliates

The old repositories have no affiliate or referral code (only analytics' HTTP referrer), so this package is new.

## What it does

- **Program, per place:** a rate (percent of what referred buyers pay for goods, after discounts, without
  delivery), a window (how long a code counts after a buyer used it), a hold (how long a commission waits for
  returns), open or by approval, terms, on or off. A new rate counts from then on.
- **Affiliates:** a person joins a place's program and gets a random 8-character code. The place may approve,
  suspend, or give one affiliate their own rate. Leaving keeps what was earned.
- **Links:** opening a link with the code is counted anonymously (`affiliates.click`, rate limited per address).
  A buyer is only **referred** once signed in (`affiliates.referral.attribute`): one referral per buyer and place,
  the latest code wins, until the window ends.
- **Commissions** come from commerce's events: a paid order whose buyer was referred, placed after the referral
  and paid before it ended, earns once per order. It waits the hold, then may be paid. Refunds shrink it to the
  share left; a cancellation takes it all. After a payout, a refund adds a negative adjustment the next payout
  nets off. The place may refuse an unpaid commission with a reason the affiliate sees.
- **Payouts** are recorded by the place: everything ready in a currency goes together, one payout at a time per
  affiliate.

## Guards against abuse

- A person's own code earns nothing; codes from suspended or pending affiliates refer nobody.
- Referral needs a signed-in buyer, so clicks alone earn nothing; an order placed before the code earns nothing.
- Only paid orders earn, after the hold, and the place can refuse.
- Affiliates see order numbers and amounts, never the buyer or the order itself.

## Later

- Sending payouts through payments (mobile money) instead of recording them by hand.
- A platform-wide program (people who bring new shops), and tiers or per-category rates.
- Notifications when a commission is earned or paid.
