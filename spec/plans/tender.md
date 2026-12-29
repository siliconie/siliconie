# Tender

A place asks for offers, others bid in secret before a deadline, people judge the bids, and one is awarded. Built on
`boq` (what is priced), `credentials` (who may bid), `scoring` (who is best) and `approvals` (who agrees to the award).

## What the old code did, and what changes

- The buyer could close bidding early and look at the prices. Here only the deadline closes it, and it only moves later.
- Evaluators saw prices while they scored. Here a tender is **opened** without prices: bidders are checked and scored
  first. **Evaluating** it then shows the prices and the ranking in one step.
- Somebody could offer part of the work and win on price. Here every bid prices everything.
- A bidder was a person with a typed company name. Here it is a place, or a person as themself.
- Nothing stopped people from judging their own firm. Here a bidder's member cannot score, judge or award, and the
  buyer's own staff cannot bid.
- There was no way to cancel, withdraw a bid, move the deadline, change the bill, invite bidders or answer questions.
- Due diligence was a free checklist. Here the tender names the credentials it needs; a bid is refused without them.
- An award changed the tender at once. Here it goes through the place's approvals, and the winner accepts or declines.

## Steps

    draft -> open -> closed -> opened -> evaluated -> awarding -> awarded
                                             ^------------|---------|      refused, taken back or declined
    cancelled, saying why, until the winner has accepted

- **Draft**: title, the bill (edited with `boq`), criteria and what price weighs, credentials needed, documents, and the
  deadline. Publishing freezes the bill; bidders see it without the buyer's own rates.
  Since 0.1.1 also the procurement method, a site visit before the deadline, and the staff's own notes, which nobody
  outside sees and which can change at any time.
- **Open**: people ask questions, and every bidder sees the answers without who asked. An **addendum** explains, adds
  documents, moves the deadline later, or gives bidders the bill as it now stands. A changed bill turns submitted bids
  back into drafts with their rates kept, tells the bidders, and needs a full day before the deadline.
- **Closed**: at the deadline, by itself. Until it is opened the buyer sees how many bids there are, not whose.
- **Opened**: staff see bidders, documents, credentials and failed specifications, and may disqualify, saying why.
  The scorers score in `scoring`.
- **Evaluated**: prices and ranking are shown and kept. A bidder may be asked to improve their price: only they can, and
  only downwards. The ranking does not change.
- **Awarding**: choosing another than the single best needs a reason. The place's approval flow for `tender.award`
  decides; where there is none, the award stands at once.
- **Awarded**: the winner accepts or declines. One who does not answer can be passed over, saying why. `tender.award.accepted` tells a contracts package what was agreed.

## A bid

One per bidder. A draft can change until it is submitted, and a submitted one can be taken back until the deadline.
Submitting hands over the credentials the tender needs, as they will stand on the closing day. Its documents are kept
by the bidder, so nobody at the buyer's can come across them before the opening. Bidders hear how they did, and why
they were left out, once the tender is awarded or cancelled.

## Who does what

`tender.read` follows tenders, `tender.manage` writes and runs them, `tender.evaluate` opens, judges and evaluates,
`tender.award` proposes awards, `tender.bid` bids for a place. Everyone signed in can bid as themself (`tender.mine.*`),
and anyone can look at public tenders.

## Later

- Splitting a tender between bidders, line by line or in lots; two rounds with a shortlist; framework agreements.
- Bid security is text, an amount (since 0.1.1: a bid with less than the tender asks is refused) and a document;
  following the money or the guarantee belongs with payments.
- A public page of results beyond the winner and the amount, which the buyer chooses to show.
