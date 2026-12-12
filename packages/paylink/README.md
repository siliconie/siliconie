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
- **Signed in, or not.** With `sign_in`, payers must be signed in, and each payment keeps who paid.
- **With a form for payer details.** `form` names a published form of the link's place. Payers answer it
  first (`form.fill.submit`) and pay with that answer as `details`; each answer pays once, and the payment
  keeps it, so staff read it with the form's answers. The form may not ask for a payment itself, and a form
  for signed-in people needs a link with `sign_in`.
- **Shared** at the setting `paylink.public_url` followed by the link's 10-letter slug, which has no letters that
  are easily mixed up.

## Operations

For a place's administrators (audience `manage`): `paylink.link.create`, `.update`, `.show`, `.list` and
`paylink.payment.list`. Roles: owner (all), manager (read).

For payers, not signed in, limited per address: `paylink.public.show {slug}`, `paylink.public.pay {slug, phone,
network?, amount?, name?, details?}` (the payer confirms on their phone) and `paylink.public.status {slug, payment}`. A
payer sees only what the link asks for and how their own payment went.

A link whose place is no longer licensed for PayLink is not found.

A payer may pay by card where a provider takes cards here: `paylink.public.pay` with `method` `card`, their email
as `phone`, and the `payer` details the provider asks for. The answer's `next_url` is the provider's page to pay
on; it sends them back to `return_url`.

## Pay For Me

A person signed in asks others to pay a payment link for them (`paylink.pfm.start`) and shares the request's
address. Anyone with it chips in from the request's page (`paylink.pfm.public.contribute`), or signed in
(`paylink.pfm.contribute`) where the place does not take guests. When the goal is met the request is `funded`:
the money goes to the place, the link counts one use, and `paylink.request.funded` is raised. When the request
expires or its requester cancels it, everyone who paid is refunded (less any fee the platform took).

- **Escrow.** While the platform holds the place's money (payments' custody), each contribution is set aside in
  the request's own escrow, so the place cannot pay it out before the goal is met.
- **Reservations.** A contribution whose payment is awaited reserves its part of the goal for
  `paylink.pfm_hold_minutes`, so two people do not pay the same last part.
- **Late money.** A payment that succeeds after its request closed never counts: the place keeps it if the
  request was funded; otherwise it is refunded.
- **Chain of sharing.** Someone may open a share of an open request (`paylink.pfm.share`): a request of their own
  for part of its goal, which closes `paylink.pfm_share_close_minutes` before it. A funded share counts as one
  contribution on the request it shares, and its money moves to that request's escrow. If that request is funded
  without it, the place keeps the share's money; if it expires or is cancelled, the share's contributions are
  refunded through the share. `paylink.pfm_share_depth` and `paylink.pfm_shares_per_request` set how deep and
  how many; a person may not share their own request, nor share one request twice.
- **Policy.** The place turns Pay For Me on (`paylink.pfm_enabled`, off by default) and sets its rules in the
  `paylink.pfm_*` settings. Where `paylink.pfm_requester_limits` allows, a requester may make them stricter for
  their own request, never looser.
- The place sees its requests and who paid (`paylink.pfm.list`, `paylink.pfm.place.show`), and asks again to
  refund a contribution whose refund failed (`paylink.pfm.refund.retry`).
- **For other packages.** `siliconie.paylink.interface.api.ask` opens a request for something another package
  owns, such as a plan, with that package's `purpose` and `reference`. When it is funded, `paylink.request.funded`
  names them, and the package does what was paid for.

## Pay questions

PayLink plugs into form's `form.collector` contract, so a form may ask for a payment with a `pay` question. The
money goes to the place that owns the form, with purpose `form.answer` and the answer's id as the reference. When
the payment succeeds or fails, PayLink tells form, which marks the answer paid or failed.

A pay question may also offer `pay_for_me`: instead of paying, the person answering (signed in) opens a Pay For Me
request for the amount, with the answer as its subject rather than a link. Others contribute as to any request,
and shares work the same way. When the request is funded the answer is marked paid; when it expires or is
cancelled, the answer is marked failed and may be given again. The place must accept Pay For Me
(`paylink.pfm_enabled`).

## Not yet

- public pages for links and requests in the apps (the operations are ready for them);
- requests for things other than a payment link, such as an order or a subscription.
