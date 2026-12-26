# siliconie-visits

A patient's visit to a health place, built on `patients`: from the queue, through triage and the clinician, to
discharge.

- **Starting a visit.** Reception starts it for a registered patient: outpatient, emergency, admission or follow-up,
  with why they came and the booking it came from, if any. A patient has one visit going at a time. Visits are
  numbered V-2026-00001 per place per year.
- **The queue** shows who is waiting: emergencies first, then urgent, then standard, each by arrival.
- **Triage.** A nurse records vital signs (temperature, pulse, blood pressure, breathing, oxygen, weight, height,
  glucose, pain). Values no person can have are refused as typing mistakes. Values out of the normal range are
  flagged, such as "temperature high", and BMI is worked out. The nurse can raise or lower the priority.
- **The clinician** calls the patient in, and the visit is theirs until it closes. They write the complaint,
  history, examination and plan, and diagnoses with ICD-10 codes, one of them primary.
- **Discharge** needs a diagnosis (unless the patient left) and an outcome: home, referred, admitted, died or left.
  Closed notes never change; a clinician adds an addendum instead. `visits.closed` tells other packages.
- **Cancelling** a visit nobody has called in yet, saying why.
- **Every look is logged** on the patient's record in `patients`: opening a visit, the history, triage, notes and
  addenda.
- **Patients see their own** finished visits (diagnoses, plan, vital signs) once their record is linked to them.
- **Roles:** Receptionist (start, queue, cancel), Nurse (also triage), Clinician, Owner and Manager (everything).

- **From a booking.** Where `bookings` is installed, reception starts a visit from a confirmed appointment, up to
  half a day early. The patient can be left out when whoever booked has one patient record here. Starting the visit
  marks the booking done; a booking for someone else, or one that is far off, is refused.

## Errors

`no_such_visit`, `no_such_patient`, `visit_already_open`, `visit_closed`, `visit_cancelled`, `visit_not_called`,
`visit_with_another_clinician`, `visit_not_closed`, `visit_seeing`; fields: `invalid_visit_kind`,
`invalid_visit_priority`, `invalid_vitals`, `vital_out_of_range`, `invalid_diagnosis`, `invalid_icd10`,
`one_primary_diagnosis`, `diagnosis_needed`, `invalid_visit_outcome`.
