# siliconie-cases

Tickets about anything a place has to deal with and close: a customer's complaint, a support request, a staff
grievance, a fault. With a number, a priority, the member who handles it, time targets, escalation, confidential
cases, staff notes, and a conversation with the person who raised it.

- **A case** has a number in its place (#1, #2…), a title and description, a **category** (the place lists its own
  in `cases.categories`), a **priority** (`low`, `medium`, `high`, `urgent`) and the **assignee** who handles it.
  It may be **about** a record another package keeps, which plugs in a `cases.subject` (see
  `siliconie.cases.interface.subjects`); `contacts` does for `contact`. It may have been **raised by** a person.
- **Status:** `new` → `open`, `pending` (waiting on someone else) or `resolved`; `open` ⇄ `pending`; `resolved` →
  `closed`; one resolved or closed can be opened again, and is to be resolved anew. Resolving keeps how. A closed
  case no longer changes.
- **Targets.** Each priority has hours to respond (to take it out of `new`) and to resolve, in the place's setting
  `cases.targets` (by default urgent 1 and 4, high 4 and 8, medium 8 and 24, low 24 and 72). A new priority sets
  new targets for those not met. At each target a job checks it: one missed is kept (`respond_missed`,
  `resolve_missed`) and the case is **escalated**. Staff can escalate one by hand too (`cases.case.escalate`).
  Each escalation raises its `level` and tells its handler and the members in `cases.escalate_to`.
- **Confidential** cases are seen only by their handler, the person who raised them, and staff with
  `cases.confidential` (owners have it; managers do not).
- **Notes** (`cases.note.add`) are for staff, and the case keeps its own: each status, assignment, escalation and
  missed target. The person who raised it never sees them. Where `thread` is installed, a case is a thread subject
  (type `case`): the person who raised it and its handlers talk there.
- **Members raise their own** with `cases.mine.raise` where the place takes them (`cases.members_may_raise`,
  on by default), follow them with `cases.mine.list` and `cases.mine.show` (without who handles it or its targets),
  and say a resolved one is solved or not (`cases.mine.answer`: closed, or open again).
- **Telling people**, where `notifications` is installed: the assignee when given one, those to escalate to when
  escalated, and the person who raised it when it is resolved. Types start with `cases.`.
- **Lists:** `cases.case.list` by status (`active` for any not resolved), priority, category, the caller's own,
  assignee, unassigned, raiser, record, missed targets, or part of the title or the number. `cases.case.counts`.
- **Packages** use `siliconie.cases.interface.api`: `of_subject`, and `move_subject` when a record becomes another.
- **Personal data.** A person's export has the cases they raised and the notes they wrote. Erasing them takes their
  name out; the place keeps its cases.

## Errors

`no_such_case`, `case_closed`, `case_cannot_move`, `case_not_resolved`, `cases_not_taken`; fields:
`invalid_case_priority`, `invalid_case_status`, `case_not_a_member`, `unknown_subject_type`, `no_such_subject`.
