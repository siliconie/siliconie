# CRM and HR, in small packages

The old `capabilities/core/crm` and `capabilities/core/hr` (services.halasoftware.com) are split into packages that
other apps use too, not only a CRM or an HR app. Shifts, approval chains, certificates, interview scores and case
notes are not rebuilt: they use `roster`, `approvals`, `credentials`, `scoring` and `thread`.

## CRM side

1. `contacts` (built): people and organisations a place deals with, whether or not they use the platform. An
   address book: customers, suppliers, candidates, parents. Duplicates are found and merged.
2. `activities` (built): calls, meetings, tasks and follow-ups about anything, with due days and outcomes.
3. `cases` (built): tickets about anything: priority, who handles it, a time to answer and to solve, escalation,
   confidential ones; notes in `thread`. For CRM cases, HR cases, a support desk.
4. `pipelines` (built): boards of stages that cards move through, with an amount and odds: deals and leads (a lead
   becomes a contact and a deal), later hiring.

## HR side

5. `positions` (built): jobs, positions, reporting lines, headcount, the roles a position grants, career paths, succession.
6. `employment` (built): staff records, employment (position, manager, type, days), contracts, history, warnings.
7. `skills` (built): a catalogue, who has which at what level, what a position needs, gaps.
8. `leave` (built): types, yearly balances, requests through `approvals`.
9. `attendance` (built): checking in and out, timesheets, overtime approval. Shifts stay in `roster`.
10. `goals` (built): for a person, team or place, nested, with progress.
11. `appraisals` (built): review cycles, feedback, improvement plans.
12. `hiring` (built): openings, candidates, applications on a pipeline, interviews scored by `scoring`, offers.
13. `training` (built): programmes, enrolments, completion; certificates go to `credentials`.
14. `compensation` (built): salaries, allowances, bonuses, benefit plans and enrolment. Payroll runs come later.

## What the old CRM did, and what changes in contacts

- Accounts and contacts were two tables, and a lead kept its own copy of the name, email and company. Here there is
  one contact, a person or an organisation, and a lead (in `pipelines`) names one.
- Email and phone were one free-text field each. Here up to five of each, phone numbers kept as +255…, so one
  contact is found by any of them and duplicates show.
- Nothing stopped the same customer being kept twice. Here adding one names the likely duplicates, and merging
  keeps one, telling other packages to move what they keep.

## What the old CRM did, and what changes in activities

- An activity was about a CRM record named by a type and an id that the CRM itself checked. Here any package plugs
  in a subject for its records, so activities are about contacts, deals, cases or job openings alike.
- "Due soon" was announced by a sweep every hour, deduplicated by the notifier. Here each activity's reminder is a
  job at its own time, and a moved time leaves the old job idle.
- Completed was the only state. Here one can also be cancelled, saying why, and opened again.

## What the old code did, and what changes in cases

- CRM cases and HR cases were two models. Here one package serves both: a category, a subject of any kind, and
  confidential cases for grievances.
- A breach was found by a sweep and only marked. Here each target is a job at its own time; a miss is kept and the
  case escalated, telling its handler and the place's escalation list. There are two targets, respond and resolve.
- Comments were one thread everyone on the case saw. Here staff notes stay with staff, and the conversation with the
  person who raised it is a `thread`.
- Only staff opened cases. Here members can raise their own with a place, follow them and say they are solved.

## What the old CRM did, and what changes in pipelines

- Leads and opportunities were two models with fixed stages written in code. Here a place makes its own boards
  (from a template or not), and the same package carries leads, deals, hiring or a purchase process.
- Converting a lead made an account, a contact and an opportunity from copies of the lead's fields. Here a lead is
  a card about a contact from the start, and promoting it starts a deal about the same contact.
- Probability was set by hand on each opportunity. Here each stage has default odds, a card may set its own, and
  the summary weights amounts by them. Cards that sit too long in a stage are marked stale.

## What the old HR did, and what changes in positions

- A position's department was another container. Here it may be the place itself or a department or branch
  inside it, and the chart nests positions by who they report to, not by department.
- Role grants were their own table, synced into authority by the employment service. Here a position lists role
  codes and says when they change; employment gives and takes them as people start, move and leave.
- Filled or vacant was a stored status. Here it is worked out from who holds the seat and its headcount, so it
  cannot drift.

## What the old HR did, and what changes in employment

- Employee status and employment status were set by hand and could disagree. Here a person has left when their
  last employment ends, and coming back reopens the same record and number.
- Granting a position's roles failed the hire when a role code was wrong. It still does, and now also when the
  hirer could not give that role by hand, so hiring cannot be used to hand out more access than the hirer has.
- A role the person already held is no longer taken away when they leave the position.
- HR cases moved to the `cases` package (a category such as grievance, confidential where needed).

## What the old HR did, and what changes in skills

- Skills were tied to employee records and position requirements only. Here any member holds skills, and any
  record a package plugs in as a target (a position now; later a job opening, a project) can need them.
- Levels were names only. Here they are 1 to 4, so a need can say "at least advanced", and fit is worked out need
  by need, with a score and whether every required need is met.
- Certification was a flag on the employee's skill. Here staff confirming a skill is kept with who and when, and a
  member changing their own level takes the confirmation back.

## What the old HR did, and what changes in leave

- Leave went through the generic requests package and only an approved record was kept. Here a request is kept
  from the start, waits on the person's manager (or the place's approval flow when it set one), and its days count
  against the balance while it waits.
- Used days were stored on the balance and could drift from the records. Here taken and waiting days are worked
  out from requests.
- Days were counted as calendar days. Here only working days count, holidays are left out, and half days are kept.
- Carrying unused days over is new, up to each kind's most.

## What the old HR did, and what changes in attendance

- Its shifts and schedule assignments are not copied: `roster` plans shifts, and a shift sets when a day starts.
- Lateness was a status someone set. Here it is worked out from the check-in, the shift or the place's start, and
  a grace time, in the place's time zone.
- Overtime was a number on the day that a manager ticked. Here it is asked for, with a reason, up to what was
  worked beyond a normal day, and decided like leave.
- Timesheets only summed hours. Here they also count late, absent and leave days, hold their days while sent, and
  can be sent back.

## What the old HR did, and what changes in goals

- A goal's owner was an organisation, department, team or employee by an opaque id. Here it is a person or the
  place itself; a department's or team's goal is its own place's, serving goals in places above.
- Goals had only a status. Here they have measures, check-ins with confidence, and progress rolled up the tree.
- A member's own goals are proposed and agreed by their manager.

## What the old HR did, and what changes in appraisals

- A review was one record with an overall rating. Here a cycle asks its own questions, makes everyone's self and
  manager reviews at once, keeps their goals as they stood, and takes peers on request.
- Who sees which review is set out: peers' are hidden from the person, a manager's is shown once sent and can be
  answered.
- Feedback and improvement plans are new.

## What the old HR did, and what changes in hiring

- Candidates, applications and interviews were HR records with fixed statuses. Here each opening has its own
  stages, a public jobs page takes applications from anyone, and signed-in candidates follow theirs and answer
  offers.
- Interviewers give verdicts kept hidden from each other until the interview is held, and score it on the opening's
  scorecard with `scoring` instead of a single number typed in.
- Hiring takes the person on through `employment`, with the hirer's own rights, instead of making a staff record
  directly.

## What the old HR did, and what changes in training

- A programme and an enrolment with a status and a score. Here courses run in sessions with seats, members ask to
  join and their manager decides, and training can be due by a day with a reminder.
- Passing keeps the certificate in `credentials` (with its expiry, so its reminders work) and the course's skills in
  `skills`, instead of a separate certification record in HR.

## What the old HR did, and what changes in compensation

- A compensation record held base pay, allowances and a bonus together, edited directly. Here pay is lines, each
  changed only through a proposal someone else approves, with a full history and a check against the job's pay
  range.
- Managers propose for their team without seeing pay. Benefit plans add the place's share, dependants and members
  joining plans themselves.
