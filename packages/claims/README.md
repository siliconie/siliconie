# siliconie-claims

Claims for something that went wrong with another package's thing: goods lost, damaged or late on a shipment.
A claim is against the place that answers for it, by a person or for a place; it asks an amount and may hold
evidence (pictures, a video, a PDF uploaded through storage). The place approves it (all, or less) or rejects it
saying why, and `claims.claim.decided` tells the subject's package, which acts on it.

The subject's package plugs in a `Subject` for its type (`claims.subject`): who answers, who may claim, at most
how much, and how people know it (`label`, such as a tracking code, kept on the claim as `subject_label`).
People and staff use `claims.evidence.upload`, `claims.claim.file`, `claims.claim.mine` and
`claims.claim.filed`; the place answering uses `claims.claim.list/show/decide`.

An approved claim for a place is settled between the two places by the subject's package (settlement). A
person's is paid by the place directly, outside the platform; the place records it with `claims.claim.pay` (and
the payment's reference), the person sees `paid_at`, and `claims.claim.paid` is told.
