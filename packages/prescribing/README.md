# siliconie-prescribing

Prescriptions written at a visit and handed out at the pharmacy, built on `patients` and `visits`.

- **Writing.** Only the clinician seeing the patient at a visit writes its prescriptions. Each medicine has a
  strength, a form (tablet, syrup, injection...), how much a dose is, the route, how many times a day and for how
  many days, and instructions. For tablets, capsules and sachets the quantity is worked out (2 tablets, 3 times a
  day, 5 days is 30); otherwise it is given. Prescriptions are numbered RX-2026-00001 per place per year.
- **Allergies.** Medicines are checked against the allergies on the patient's record before writing, and when
  written. A match is refused unless the clinician says why to go ahead; that reason is kept. Matching is by name,
  so the record should name what the patient reacts to as it is prescribed.
- **The pharmacy** sees what is waiting, oldest first, and hands it out in one go or in parts, never more than is
  left. A medicine linked to an `inventory` variant is taken out of stock as it is handed out (once per handing out);
  a place without inventory hands out medicines without a variant.
- **Cancelling** by the prescriber, before anything is handed out, saying why.
- **Every look is logged** on the patient's record. Patients see their own prescriptions once their record is linked
  to them. `prescribing.issued` and `prescribing.dispensed` tell other packages.
- **Roles:** Clinician (write, cancel, check allergies), Pharmacist (hand out), Owner and Manager (both).

## Errors

`no_such_prescription`, `no_such_visit`, `not_your_visit`, `allergy_on_record`, `prescription_dispensed`,
`prescription_cancelled`, `prescription_handed_out`, `no_pharmacy_stock`; fields: `invalid_prescription_item`,
`say_how_much`, `invalid_dispense_line`, `more_than_prescribed`.
