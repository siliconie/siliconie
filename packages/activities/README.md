# siliconie-activities

Calls, meetings, visits, emails, messages, tasks and notes a place's staff did or will do, about anything the
place keeps: a contact, a deal, a case, a job opening. With who looks after it, who takes part, when it is due, a
reminder, and what came of it.

- **About anything.** A package whose records activities can be about plugs in an `activities.subject` for its type
  (see `siliconie.activities.interface.subjects`); `contacts` does for `contact`. The subject says which place keeps
  a record, so an activity is only ever about one of the place's own. An activity may be about nothing in
  particular, too.
- **Kinds:** `call`, `meeting`, `visit`, `email`, `message`, `task`, `note`. Calls, emails and messages may say
  whether they came `in` or went `out`; calls, meetings and visits how many `minutes` they took.
- **Open, then done or cancelled.** `activities.activity.done` keeps what came of it (done twice, the first
  stands); `cancel` keeps why; `reopen` opens it again. A note, and anything recorded with `done: true`, is kept done.
  Only open ones change.
- **Who:** the `owner` (the caller unless said) and up to 20 `people` taking part, all members of the place.
- **Due times and reminders.** `due_at` carries its time zone. With `remind_minutes`, the owner is told that long
  before, where `notifications` is installed (type `activities.<kind>`, so they can mute a kind). Moving the time
  plans a new reminder and leaves the old one idle; one done or cancelled is not reminded of.
- **Lists:** `activities.activity.list` by record, kind, status, owner, the caller's own (`mine`: those they look
  after or take part in), `overdue`, or a time range; `activities.activity.counts` says how many are open, overdue,
  and due in the next day.
- **Packages** use `siliconie.activities.interface.api`: `of_subject` lists what was done about a record;
  `move_subject` moves activities from one record to another, as contacts does when two are merged.
- **Personal data.** A person's export has the activities they made, look after or take part in. Erasing them takes
  them out; the place keeps its record of what was done.

## Errors

`no_such_activity`, `activity_closed`, `activity_is_a_note`; fields: `invalid_activity_kind`,
`invalid_activity_direction`, `invalid_activity_status`, `invalid_datetime`, `needs_time_zone`, `needs_due_at`,
`unknown_subject_type`, `no_such_subject`, `activity_not_a_member`, `out_of_range`, `too_many`, `too_long`.
