# siliconie-leave

Kinds of leave, yearly balances with carry-over, holidays, and requests decided by a manager or the place's
approval flow. For staff, but also volunteers, students or any members who take time off.

- **Kinds** (`leave.configure`): a name, paid or not, days a year for each person, how many unused days carry into
  the next year, how much notice it needs, whether a balance may go below zero (as for sick leave), and whether
  half days are allowed.
- **Holidays** are days off for everyone; they and the days nobody works (the `leave.working_days` setting,
  Monday to Friday by default) do not count. A request counts working days only, with a half day at either end.
- **Balances.** Each person's balance of a kind in a year is made with the kind's allowance the first time it is
  needed. Staff can change the allowance, what was carried, or add an adjustment (also below zero), with a note.
  Taken and waiting days are worked out from requests, so they cannot drift. `leave.year.close` carries what is
  left, up to each kind's most, into the next year; run again, it sets the same.
- **Asking.** Members ask (`leave.mine.request`), seeing first how many days it takes and what is left
  (`leave.mine.preview`). Leave cannot overlap other leave, run across years, or take more days than are left
  (unless the kind allows it), and must give the kind's notice.
- **Deciding.** A request goes to the person's manager where `employment` is installed; they decide it with
  `leave.team.decide`. Where `approvals` is installed and the place set a flow for `leave.request`, it goes through
  that instead. Otherwise HR people decide it. Nobody decides their own; rejecting needs a reason. With
  `notifications`, the manager is told of a request and the person of the decision.
- **Cancelling.** People take back requests that wait or have not started; HR can cancel any that is not over.
  HR can also record leave for someone, without notice, approved at once.
- **Seeing it.** `leave.calendar.show` for HR; `leave.away.list` for members: who is away, names and days only
  (managers see their team).
- **Packages** use `siliconie.leave.interface.api`: `days_off` and `on_leave` (working days only), and
  `holidays`.
- **Personal data.** A person's export has their balances and requests. Erasing them clears reasons and notes; the
  days taken stay, as employers must keep them.

## Errors

`no_such_request`, `no_such_holiday`, `too_little_notice`, `too_long_ago`, `overlaps_leave`, `not_enough_days`,
`request_not_pending`, `request_closed`, `leave_started`, `own_leave`, `decided_in_flow`; fields: `no_such_kind`,
`kind_archived`, `kind_exists`, `invalid_leave_days`, `invalid_working_days`, `ends_before_it_starts`,
`half_twice`, `no_half_days`, `spans_years`, `no_working_days`, `holiday_exists`, `invalid_request_status`,
`invalid_answer`, `invalid_range`, `leave_not_a_member`, `invalid_date`.
