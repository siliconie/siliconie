# siliconie-maternity

Maternity care, built on `patients`.

- **A pregnancy** is opened for a patient with the first day of her last period, or the expected day of delivery
  from a scan (worked out from the period when left out, 280 days on), with how many pregnancies and births she
  has had and any risk factors. One pregnancy is open per mother at a time. Pregnancies are numbered
  ANC-2026-00001.
- **Antenatal contacts** record weight, blood pressure, fundal height, the baby's heart rate and presentation, with
  notes; they never change. The weeks of pregnancy are worked out, and warning signs flagged: blood pressure of
  140/90 or more, a heart rate outside 110 to 160, a breech or transverse baby from 36 weeks. The next contact is the
  next of the WHO's eight (12, 20, 26, 30, 34, 36, 38 and 40 weeks), unless one is given.
- **The due list** shows mothers whose next contact is due within the days asked, or overdue, soonest first, with
  last time's warning signs.
- **The delivery**: when, how (normal, assisted, caesarean), where (facility, home, on the way), the mother's blood
  loss and complications, and each baby's sex, weight and Apgar scores, alive or not. Each baby born alive is
  registered as a patient, "Baby of" the mother until the family chooses a name. `maternity.delivered` tells other
  packages, with the babies' records. A pregnancy can also end in a loss, or be transferred elsewhere.
- **Figures** for a period: ongoing pregnancies and how many have risk factors, deliveries by mode and the
  caesarean rate, babies, stillbirths and low birth weights, contacts per delivery and losses.
- **Every look is logged** on the mother's record. A mother whose record is linked to her sees her due date and
  the dates of her contacts, not the notes.
- **Roles:** Receptionist (the due list and figures), Clinician and Nurse (everything), Owner and Manager.

## Errors

`no_such_pregnancy`, `no_such_patient`, `not_a_mother`, `pregnancy_open_already`, `pregnancy_over`; fields:
`give_lmp_or_edd`, `not_a_likely_date`, `para_beyond_gravida`, `not_a_likely_value`, `invalid_presentation`,
`give_each_baby`, `invalid_delivery_mode`, `invalid_birth_place`, `invalid_ending`, `invalid_maternity_period`.
