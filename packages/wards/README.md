# siliconie-wards

Wards and beds for inpatient care, built on `patients` and `visits`.

- **Wards and beds.** The place keeps its wards: a kind (general, maternity, paediatric, surgical, icu, isolation,
  private), who it takes (any, female or male), and what a night in one of its beds costs. Beds are added by label
  (F1, F2) and are free, occupied, being cleaned or closed. A ward with patients in it can't be closed.
- **Admitting.** A clinician or nurse admits the patient of a visit to a free bed, saying why. A patient is on one
  ward at a time, and a ward for one sex doesn't take the other. Admissions are numbered ADM-2026-00001.
- **Moving.** The patient moves to another free bed, in the same ward or another; the bed they leave is marked for
  cleaning. Every move is kept.
- **Ward rounds.** Notes and a plan on each round, which never change once written.
- **Discharge** with an outcome (home, referred, died, left) and a summary. The bed is marked for cleaning, and
  `wards.discharged` tells other packages. An admission made in error can be cancelled before any ward round, and
  its bed is free again at once.
- **Bed charges.** The nights of a stay are the midnights passed where the place is (Dar es Salaam by default), at
  least one, charged at each ward's price for the nights spent there. `wards.admission.charges` gives them as lines
  ready for a visit's bill (`insurance.visit.bill`).
- **The board and census.** Who is in which bed now (names only, no clinical notes), and for each ward its beds,
  how many are occupied, free, being cleaned or closed, and occupancy; with admissions and discharges today and the
  average stay over the last 30 days.
- **Every look is logged** on the patient's record. A patient whose record is linked to them sees their own stays
  and, once discharged, the summary; never the ward rounds.
- **Roles:** Receptionist (the board, census and charges), Clinician and Nurse (also admit, move, rounds,
  discharge, bed cleaning), Owner and Manager (also the wards and beds).

## Errors

`no_such_ward`, `no_such_bed`, `no_such_admission`, `no_such_visit`, `no_such_patient`, `visit_cancelled`,
`already_admitted`, `ward_closed`, `ward_has_patients`, `bed_not_free`, `bed_occupied`, `bed_label_taken`,
`wrong_ward_for_patient`, `same_bed`, `not_on_the_ward`, `admission_has_rounds`; fields: `invalid_ward_kind`,
`invalid_ward_sex`, `invalid_nightly_charge`, `give_bed_labels`, `invalid_bed_status`, `invalid_discharge_outcome`.
