# siliconie-insurance

Health insurance at a clinic or hospital, built on `patients` and `visits`.

- **Schemes.** The place lists the schemes it takes: public (such as NHIF), private, employer or community, each in
  a currency. A scheme it stops taking is switched off, never removed.
- **Cover.** A patient's cover is with one scheme, under a member number (unique in that scheme), with the
  principal member's name when the patient is a dependant, and the dates it is valid. Cover can be ended.
- **Claims.** A claim is for one visit, against the patient's cover that was valid on the day they came: one per
  visit and cover (a rejected claim can be made again). It lists what the visit cost (consultation, tests,
  medicines) with quantities and amounts, and is numbered CLM-2026-00001. A draft can change; once submitted, what
  it claims never does.
- **The scheme's answer** is recorded as the amount it approved: all of it (approved), part (partly approved) or
  nothing (rejected), saying why when it was cut, with the scheme's reference. Then the payment is recorded with
  its reference. `insurance.claim.decided` and `insurance.claim.paid` tell other packages.
- **What is owed**, per scheme: claims waiting for an answer, and approved claims not yet paid.
- Cover is checked on the day of the visit in the place's time zone (`insurance.time_zone`, Africa/Dar_es_Salaam
  by default). Every claim and new cover is logged on the patient's record.
- **Roles:** Receptionist (cover), Claims clerk (also claims), Owner and Manager (also the schemes).

What the patient pays themselves is billed with `billing`; tying claims to a visit's invoice comes later.

- **Billing a visit.** `insurance.visit.bill` splits a visit's charges once. With cover, each line is covered
  unless it says not; the scheme pays covered lines less the co-payment (the cover's percent, else the scheme's,
  0 by default) and that becomes a draft claim. The patient's share (uncovered lines and the co-payment) is
  invoiced through `billing` where it is installed, to the patient's account or name, with the visit as its
  source; without billing it is only recorded. A claim the scheme later cuts doesn't change the patient's invoice.

## Errors

`no_such_scheme`, `no_such_cover`, `no_such_insurance_claim`, `no_such_visit`, `no_such_patient`, `scheme_not_taken`,
`member_number_taken`, `visit_cancelled`, `not_covered_that_day`, `visit_claimed_already`, `claim_submitted`,
`claim_not_submitted`, `claim_decided`, `claim_not_approved`, `claim_paid`; fields: `invalid_scheme_kind`,
`ends_before_it_starts`, `invalid_claim_item`, `more_than_claimed`, `say_why_it_was_cut`, `invalid_claim_status`.
