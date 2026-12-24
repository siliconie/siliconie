# siliconie-enrolment

A school's or college's students, built on `academics`.

- **Students** are the place's records: a number (S00001, or the place's own), name, birthday, and an account if
  they have one. Each has up to six **guardians** to reach; a guardian with an account sees the student.
- **Enrolment** in a programme at a stage, starting in a year or term; suspended, resumed, withdrawn, graduated or
  transferred with a reason. A student with nothing left is no longer active.
- **Classes.** A student sits in one class of their programme and stage per year or term (never past its
  capacity); placing them in another moves them. Students and guardians with accounts are told.
- **Moving on.** `enrolment.promote` moves a whole class up a stage into a class of next year, leaving those who
  repeat, or graduates it from the last stage.
- **From admissions.** Where `admissions` is installed, an admitted applicant becomes a student with their
  guardian, enrolled in the intake's programme.

It tells `academics` which years and classes have students, so they are not removed. Registers and gradebook read
who sits in a class through `siliconie.enrolment.interface.api`.
