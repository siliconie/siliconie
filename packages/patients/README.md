# siliconie-patients

A health place's patients and their records: a clinic, a hospital, a dispensary, a dental or eye practice.

- **Patients** are registered at reception with a name, sex, date of birth, phone, address, national ID and up to
  five next of kin. Each gets the clinic's own number, or the next one (P-000001), unique at the place. Reception
  finds them by name, number, phone or national ID, and sees no more than that.
- **The clinical record** (blood group, allergies with how severe, conditions with ICD-10 codes, notes) is opened
  and changed only by clinical staff. Other health packages (visits, prescribing, labs) read allergies through the
  `api`, never the whole record.
- **Every look is logged.** Opening a record, changing it, linking it or archiving it writes who did it and when to
  the record's access log, never the contents. Owners and managers see the log; so does the patient.
- **The patient's own account.** A record can be linked to the patient's account, and they're told. They then see
  their record and its access log. One account is one patient per place.
- **Archiving** hides a record from searches and stops changes; it can be restored. Records are never deleted.
- **Personal data.** An export gives a person's records and their access logs. Erasing unlinks their account but
  keeps the records, because a health place must keep its patients' records.
- **Other health packages** read a patient's details and log their looks through
  `siliconie.patients.interface.api`, and can register a patient there (maternity registers newborns). A date of
  birth may be a day past the server's date, since it is the place's.
- **Roles:** Receptionist (register and find), Clinician (also open and change records), Owner and Manager (also
  the access log and archiving).

## Errors

`no_such_patient`, `patient_number_taken`, `patient_archived`, `person_already_a_patient`; fields: `invalid_patient_sex`,
`invalid_date_of_birth`, `invalid_blood_group`, `invalid_allergy`, `invalid_condition`, `invalid_icd10`,
`invalid_patient_number`, `invalid_phone`, `invalid_email`, `nothing_to_change`.
