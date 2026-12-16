# siliconie-tracking

Where things are, for anything a package declares trackable.

- **Milestones**: steps a thing reached (`picked_up`, `arrived`, `delivered`...), recorded by the package that
  owns it with `tracking.record(...)`, never changed.
- **Positions**: where it was at a moment, reported with `tracking.position.report` by whoever its package allows
  while it moves. At most one every few seconds is kept, for `tracking.position.keep` (30 days by default).

A package makes its things trackable by declaring that their type implements `tracking.subject` and plugging in
a `Subject` for that type: the place a thing belongs to, who may follow it, who may report where it is, and
whether it is moving now. People then use `tracking.milestone.list`, `tracking.position.show` and
`tracking.position.report`; a package that reports for many things at once uses `tracking.report(...)`.
