# Approvals

Who approves what, in which order. The second of the small packages tenders and contracts will be built on; also for
purchase orders, payouts, refunds, leave and anything else a place wants a second person to agree to.

## What the old code did, and what changes

- `authority` had approvals with one step: anyone holding a permission decided. Kept from it: the approved action runs
  in the approval's own transaction, so an approval never leaves the work half done.
- Nothing noticed when the record changed between asking and approving. Here a request keeps a fingerprint of what was
  asked, and approving something that changed since is refused.
- Some kinds could allow approving one's own request. Here nobody can, and there is no switch for it.

## What it keeps

- **Flow**: for one place and one kind of thing (`tender.award`), the steps in order. A step has a title, roles and
  people who may decide, how many must agree, and an amount above which it is needed. A flow reaches the places inside,
  up to the edge of the organisation. The nearest one counts, unless one above is `fixed`.
- **Request**: one thing waiting for approval, with the steps as they were when it was asked: changing a flow never
  changes what is already waiting.
- **Decision**: one person's answer at one step, with their note. Never changed.

## Rules

- The person who asked, and anyone the owning package says was involved (who prepared it, say), cannot decide.
- A person decides a request once, whatever number of steps names them.
- One refusal ends it, and must say why. To try again, ask again.
- With no flow set, one owner or manager must agree. A flow with no steps means no approval is needed: a place chooses
  that itself, for a business run by one person, say.
- A step above an amount is also needed when the request has no amount, or is in another currency than the flow.
- Only people decide: not services, devices or the system.
- The answer is the owning package's to carry out: it plugs in an `approvals.subject` for its type. A failure there
  undoes the decision, and the request stays waiting.

## Who sees what

Holders of `approvals.read` see every request in the place. Others see what they asked for, and what they may decide or
have decided. Deciding also needs `approvals.decide`, so a name in a flow is not enough after someone loses their job.

## Later

- Standing in for someone who is away; reminders when a step waits too long.
- Screens.
