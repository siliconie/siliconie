# siliconie-registers

A class's register, built on `academics` and `enrolment`.

- **Taking.** A register is taken for a day (by the class teacher) or for one subject's lesson that day (by its
  teacher). Everyone who sits in the class is marked; those not named are present. Late can carry minutes.
- **Correcting.** Teachers may still change a register for a few days (`registers.days_to_correct`, 7); the office
  may take or correct any, and excuse an absence or lateness with why.
- **Telling.** Guardians with accounts are told of each new absence (`registers.tell_guardians`), where
  notifications is installed.
- **Seeing.** A class's summary gives each student's present, absent, late and excused counts and attendance
  rate over some days; a student and their guardians see their own.

It tells `academics` which classes have registers, so they are not removed.
