# siliconie-theatre

Operating theatres, built on `patients` and `visits`.

- **Theatres and lists.** The place keeps its theatres. A clinician books an operation for the patient of a visit:
  the procedure (and its code, if wanted), the theatre, when and for how long, elective, urgent or emergency, the
  surgeon (whoever books, by default) and the anaesthetist. A theatre takes one operation at a time; only an
  emergency may go on a list that is full. Operations are numbered OP-2026-00001. A day's list shows each theatre's
  operations by time, emergencies first, with the patient's name but not the record.
- **The surgical safety checklist**, after the WHO's, in three steps: sign in before anaesthesia, time out before
  the first cut, sign out before the patient leaves. Every check is answered yes, or n/a where it may not apply
  (the site marked, antibiotics, imaging, specimens). A "no" stops the patient there until it is put right; who
  answered and when is kept. Sign in checks the patient in, and the time out starts the operation.
- **The operation record** is written with the sign out: anaesthesia, what was done, findings, complications, blood
  lost, specimens and implants. It never changes; corrections go in addenda. `theatre.finished` tells other
  packages.
- **Moving and cancelling.** An operation is moved until the patient is signed in, and cancelled, saying why, until
  it starts.
- **Figures** for a period: operations booked, finished and cancelled, by urgency, how long they took on average,
  and how many elective ones started within 15 minutes of their time.
- **Every look is logged** on the patient's record. A patient whose record is linked to them sees their own
  operations, not the record.
- **Roles:** Receptionist (lists and figures), Nurse (also the checklist and the record), Clinician (also booking),
  Owner and Manager (also the theatres).

## Errors

`no_such_theatre`, `no_such_operation`, `no_such_visit`, `no_such_patient`, `visit_cancelled`, `theatre_closed`,
`theatre_booked_then`, `operation_under_way`, `operation_done`, `not_booked`, `not_signed_in`, `not_in_theatre`,
`operation_not_finished`, `safety_check_failed`; fields: `invalid_urgency`, `invalid_operation_minutes`,
`invalid_operation_time`, `answer_every_check`, `invalid_anaesthesia`, `invalid_blood_loss`,
`invalid_theatre_period`.
