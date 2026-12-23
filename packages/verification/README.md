# siliconie-verification

Places and people prove who they are (KYC and KYB): a **claim** with evidence, decided by platform staff.

- **Claims** say one thing, such as "we are registered", "this is my national ID", "we hold this licence". Each has
  a kind, the details claimed, and up to 20 evidence files. A place's managers claim for the place; a person claims
  for themself.
- **Review** is done by platform staff: they take a claim, record each **check** they made (passed, failed or not
  applicable) and how (document review, registry lookup, site visit...), then verify it until a date, or reject it
  with a reason. Nobody decides a claim they made. A verified claim can be revoked.
- **Standing** is what a place or person has verified now. A verified claim whose date has passed reads as expired
  and no longer counts. Reminders go before it expires, and when it has.
- Verifying one thing never implies another: each kind is its own claim.

Places use `verification.claim.*`, people `verification.mine.*`, staff `verification.review.*`. Anyone signed in may
see a place's standing (`verification.place.show`), never its details. Other packages use
`siliconie.verification.interface.api` (`standing`, `is_verified`, `person_is_verified`).
