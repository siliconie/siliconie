# siliconie-attendance

Checking in and out, lateness against shifts, overtime, and timesheets a manager approves. For staff, but also
volunteers, students or crews: anyone who should be somewhere at a time.

- **Checking in and out.** Members check in and out (`attendance.me.check_in`, `me.check_out`), saying where
  they are if the app wants to. One day each, on the place's day (`attendance.time_zone`). Someone who checked in
  more than 20 hours ago cannot check out; HR set when they left.
- **Late or on time.** Work starts at the person's shift where `roster` is installed and they have one that day,
  else at `attendance.day_starts` (08:00). Within `attendance.grace_minutes` (10) is on time.
- **HR keep days** (`attendance.day.record`): times, a break, a status (present, late, half day, absent) and a
  note, for anyone who forgot, was absent, or was out on the place's business. A status HR set stays.
- **Overtime.** On a day they checked out, people ask for overtime up to what they worked beyond a normal day
  (`attendance.day_minutes`, 480). One a day.
- **Timesheets.** People make a timesheet for up to 31 days, not past today and not overlapping another. It counts
  days worked and late, minutes, approved overtime, days off and days absent: working days
  (`attendance.working_days`) with no check-in, not on leave and not a holiday (with `leave`). Sending it counts
  again and holds its days until it is decided; one sent back lets them go to be corrected and sent again. HR can
  send an approved one back too.
- **Deciding.** Overtime and timesheets go to the person's manager where `employment` is installed
  (`attendance.team.*`), else to HR. Nobody decides their own; rejecting needs a reason. With `notifications`,
  the manager is told and the person hears the answer.
- **Seeing it.** `attendance.today.show` (who came, who is in, who of the staff has not come) and
  `attendance.report.show` (each person's period) for HR; `attendance.team.today` for managers.
- **Packages** use `siliconie.attendance.interface.api`: `approved_sheets` (for payroll).
- **Personal data.** A person's export has their days, overtime and timesheets. Erasing them clears where they
  were and what they wrote; the hours stay, as employers must keep them.

## Errors

`no_such_day`, `no_such_claim`, `no_such_sheet`, `already_checked_in`, `day_already_kept`, `not_checked_in`,
`forgot_to_check_out`, `day_on_a_sheet`, `no_finished_day`, `more_than_worked`, `overtime_exists`,
`claim_not_pending`, `own_claim`, `sheet_overlaps`, `sheet_sent`, `sheet_not_sent`, `sheet_not_approved`; fields:
`attendance_not_a_member`, `invalid_clock`, `invalid_period`, `invalid_day_status`, `out_before_in`,
`day_too_long`, `absent_with_times`, `not_that_day`, `in_the_future`, `invalid_answer`.
