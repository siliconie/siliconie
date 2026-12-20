# Contracts

Work agreed between a place and a contractor, the changes to it, and what is certified and paid as it gets done: the
new PayTrack. Built on `boq` (the bill, the agreed rates, work measured to date) and `approvals`.

## What the old code did, and what changes

- The app worked out each certificate and the server kept whatever it was sent. Here the server works it out from the
  measured work, and nobody can type in an amount due.
- Retention was a running number changed by hand-made movements. Here every certificate says what should be held by
  now; the ledger is read from the certified ones, so the two cannot disagree.
- The certificate at completion forgot to hold retention on its own new work, a retention limit nobody had set meant
  nothing was held, a "separate instrument" took the release off twice, and the advance and the defects holdback were
  never applied. One calculation now makes every certificate.
- A variation was a typed amount. Here it is the changed bill, at the agreed rates, and the contractor agrees to it.
- Certificates had no approval, and nothing stopped two people from issuing at once.

## A contract

    draft -> (approving) -> sent -> active -> completed -> closed
      ^______________________|        |-> terminated ---^         cancelled, until it is signed

- It starts by itself when a tender's award is accepted, with the winner, the bill and their rates; or staff start one
  from a bill of their own, whose rates are then the agreed ones. The second kind needs approval before it is sent.
- Staff fill in the terms and send it. The contractor accepts, or sends it back saying why. Then the terms are fixed.
- **Terms**, in percent: VAT, retention and its limit, how much of it is released at completion, the advance and how
  fast it is recovered. Also damages a day for lateness and their limit, days to pay, days for defects, and whether
  more may be measured than the bill has. All sums are without VAT.

## Changes

Staff change the bill in boq and propose it, with days added to the time if any. It goes through `contracts.change`
approvals and then to the contractor. Only when both agreed do the new sum, bill and end day count. Agreed rates never
change: a line the bill gained has the bill's rate, and the rest keep theirs. Work already measured cannot be taken out.

## Certificates

One at a time. The contractor claims what is done to date, or staff start one. Staff value it: they correct the
quantities, set damages (never more than the lateness allows) and other deductions, which can later be given back but no more
than that, and certify. `contracts.certificate`
approvals decide, and the valuer and whoever sides with the contractor cannot. Nothing certified changes: a mistake is
put right by the next one.

Everything is counted **to date**, and what is due is the difference from the last certificate:

    work measured
    - retention           the work x the rate, up to the limit; less the share released at completion; 0 at the end
    + advance paid
    - advance recovered   the work x the recovery rate, up to the advance; all of it from completion
    - damages - other deductions
    = due to date - certified before = due now, + VAT

When that is below zero nothing is due, and the difference is carried to the next certificate.

- The **advance** has its own certificate.
- The **final** one comes after the defects period, or after a termination. It holds nothing back and closes the
  contract.

## Payments

Staff record what they paid on a certificate, and tax they withheld, up to what is payable. One recorded by mistake is
voided, saying why. They are reminded on the day it is due.

**Online**, where `billing` is installed and the contractor's place has its licence and a payment provider. The first
online payment makes an invoice from the contractor's place to the buyer's, for all that was certified; what was recorded
by hand before counts on it. From then on billing holds the balance and both ways of paying go through it, so
nothing is paid twice: one online payment at a time, and none by hand while one waits. The invoice is *managed*:
billing's own screens cannot change it. Money goes to the contractor's place, through its providers, and is recorded here
once it went through. It cannot be voided. An answer that comes after its provider was given up on is still recorded,
even past what was due. A person working as themself has no place to be paid into, so they are paid another way.

Certificate payments stay out of `settlement`, which would set them off against other debts.

## Who does what

`contracts.read`, `contracts.manage` (contracts, changes, completion), `contracts.value` (value work),
`contracts.certify`, `contracts.pay`; and for the contractor `contracts.work`, or `contracts.mine` as themself.

## Later

- Materials on site, price adjustment for inflation, and interest on late payment.
- Money the contractor sends back for an online payment shows in payments and billing, not on the certificate.
- Subcontracts that follow the main contract's certificates.
