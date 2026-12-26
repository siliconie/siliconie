# siliconie-immunisations

Vaccines given at a clinic, built on `patients`.

- **The schedule:** the place lists its vaccines, each with a short code (BCG, OPV, PENTA) and each dose's age in
  weeks, such as 6, 10 and 14 (0 is at birth). A vaccine no longer used is switched off.
- **A patient's card** counts from their date of birth: every dose of every vaccine, the day it is due, and whether
  it was given, is overdue, is due within a week, or is still to come.
- **Giving a dose** records the day, batch, site (arm, thigh, by mouth) and notes. Doses of a vaccine go in order,
  at least four weeks apart, never more than the schedule has, and never in the future or before birth. A dose
  recorded in error is voided with a reason, the last of its vaccine first; doses never change otherwise.
- **The due list** shows patients on the schedule with doses overdue or due within the days asked, most overdue
  first. Giving a dose puts the patient on the schedule; staff can also put them on it before the first dose.
- **Reminders:** a few days before each dose's day, whoever the record is linked to (a parent, for a child) is
  told through notifications, if the dose is still not given.
- **Figures** for a period: doses given by vaccine, patients on the schedule, how many are up to date or behind.
- **Every look is logged** on the patient's record. A patient or parent whose record is linked to them sees the
  card, without batches or notes.
- **Roles:** Receptionist (cards, the due list and figures), Clinician and Nurse (also give and void doses),
  Owner and Manager (also set up the schedule).

## Errors

`no_such_vaccine`, `no_such_patient`, `no_such_dose`, `vaccine_code_taken`, `date_of_birth_needed`,
`vaccine_not_in_use`, `every_dose_given`, `too_soon_after_last_dose`, `dose_voided`, `later_dose_given`; fields:
`invalid_vaccine_code`, `invalid_dose_weeks`, `not_a_likely_date`, `invalid_site`, `invalid_immunisation_period`.
