# siliconie-paylink

Payment links for Siliconie: a place makes a link, shares its address, and anyone pays it from a public page
without signing in. Each payment is a real payment of `siliconie-payments`, through whichever provider the place
uses (AzamPay, Selcom, M-Pesa, Flutterwave…).

## What a link is

- **Fixed or open.** A fixed link asks for one amount. An open link lets the payer choose, between an optional
  least and most: a donation page, a tip jar.
- **Once or many times.** `max_uses` 1 makes a one-time invoice; with no limit and no `expires_at` it stays open.
  Expired and used up are never stored; they are worked out when asked.
- **Paused** with `active` false, and changed at any time; its address and what was paid through it stay.
- **Counted.** Each payment that succeeds adds a use and its amount to the link.
- **Shared** at the setting `paylink.public_url` followed by the link's 10-letter slug, which has no letters that
  are easily mixed up.

## Operations

For a place's administrators (audience `manage`): `paylink.link.create`, `.update`, `.show`, `.list` and
`paylink.payment.list`. Roles: owner (all), manager (read).

For payers, not signed in, limited per address: `paylink.public.show {slug}`, `paylink.public.pay {slug, phone,
network?, amount?, name?}` (the payer confirms on their phone) and `paylink.public.status {slug, payment}`. A
payer sees only what the link asks for and how their own payment went.

A link whose place is no longer licensed for PayLink is not found.

## Not yet

- a public payment page in the apps (the operations are ready for one);
- Pay For Me (people chipping in towards one goal), which needs wallets to hold the money.
