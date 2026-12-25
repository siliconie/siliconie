# siliconie-labs

Lab tests ordered at a visit, built on `patients` and `visits`.

- **The catalogue.** The lab keeps its tests, each with a code (HB, MRDT), a sample (blood, urine, stool...) and
  what a result is: a number against a normal range in a unit, with optional critical limits, or one of a set of
  answers (positive, negative) of which some are abnormal.
- **Ordering.** The clinician seeing a patient orders tests by code, urgent or not. Each test is copied onto the
  order as it was, so a later change to the catalogue never changes an order. Orders are numbered LAB-2026-00001.
- **The worklist** shows what is still to do, urgent first, then oldest. The lab records the sample's number when it
  is taken, then enters a result for every test. Numbers are flagged L or H against the range, and answers A when
  abnormal; beyond a critical limit is marked critical.
- **Checking.** Someone other than whoever entered the results checks and releases them. Released results never
  change. `labs.released` tells other packages, and the clinician who ordered is told, at once and marked
  CRITICAL when any result is.
- **Cancelling** an order before release, saying why.
- **Every look is logged** on the patient's record. Patients see their own released results once their record is
  linked to them.
- **Roles:** Clinician (order, read), Lab technician (also samples, results, release), Owner and Manager (also the
  catalogue).

## Errors

`no_such_lab_order`, `no_such_test`, `no_such_visit`, `no_such_patient`, `not_your_visit`, `test_code_taken`,
`lab_order_collected`, `lab_order_resulted`, `lab_order_released`, `lab_order_cancelled`, `lab_order_not_collected`,
`lab_order_not_resulted`, `check_someone_elses_results`; fields: `invalid_test_code`, `invalid_sample`,
`invalid_test_kind`, `give_the_answers`, `not_an_answer`, `range_upside_down`, `not_a_number`, `choose_tests`,
`unknown_test`, `not_on_the_order`, `every_test_needs_a_result`.
