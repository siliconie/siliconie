# siliconie-defects

Snag lists: things that are wrong and must be put right, on a building being handed over, a rented flat, an office
or a school.

- **A defect** has a title, where it is, what it is about (a site, a unit, a handover), a trade (plumbing,
  electrical, finishes), a priority (low to urgent), a description and photos. It is numbered like
  DEF-2026-00001. Staff raise defects, and so can any member of the place with `defects.mine.raise`, a tenant for
  example.
- **Fixing.** Staff give it to a member of the place (a contractor's foreman, a caretaker) by a day, and they are
  told. They fix it with a note and photos, or dispute it with why, and whoever raised it is told. Giving it out
  again ends a dispute; staff can also withdraw it.
- **Checking.** Someone other than whoever fixed it closes it, or reopens it with why, and the fixer is told
  again. Whoever raised it hears when it is closed. Every step is kept in the defect's history.
- **Liability period:** for something handed over, the day and how many months (12 by default) the builder must
  still fix defects. A defect raised against it says whether it came within the period, and the list of periods
  shows the days left and the defects still open.
- **The list** filters by status, what it is about, trade and who has it, with a summary: by status, open ones by
  trade and priority, overdue, disputed and unassigned.
- **Roles:** **Runs the snag list** raises, gives out, checks and withdraws defects; owners and managers also set
  liability periods.

## Errors

| Code | When |
| --- | --- |
| `no_such_defect`, `no_such_liability_period` | not in this place |
| `liability_period_exists` | change the period instead |
| `not_your_place_to_raise` | only members of the place raise defects there |
| `defect_fixed`, `defect_closed`, `defect_withdrawn`, `defect_not_fixed` | the defect isn't in the right state |
| `check_someone_elses_fix` | whoever fixed it doesn't close it |
