# siliconie-inspections

Checklists, inspections against them, and actions for what failed: site safety walks, quality checks, kitchen
hygiene, vehicle checks, handover inspections.

- **A checklist** has items, each a question with a short key, a section, a weight (0 to 100), guidance, and
  whether it is critical. It has a pass mark (80% by default). Changing its items starts a new version; an
  inspection keeps the items it started with.
- **An inspection** names what was inspected (the subject, and optionally a record in another package such as a
  site), and is numbered like INS-2026-00001. Only whoever started it answers it: pass, fail or na, with a note
  and photos (a fail must say what failed).
- **Submitting** needs every item answered. The score is the weight that passed over the weight that applied, and
  the inspection passes if it reaches the pass mark and no critical item failed.
- **Actions.** Each failed item becomes an action. Staff give it to a member of the place with a due day, and the
  owner is told. The owner, or staff, mark it done with a note; whoever started the inspection is told. Someone
  other than whoever did it verifies it, or reopens it with why. Lists show what is open or overdue.
- **Roles:** an **Inspector** carries out inspections and follows up actions; owners and managers also set up
  checklists. Anyone given an action sees and finishes their own with `inspections.mine.*`.

Due days count in the place's time zone (`inspections.time_zone`, Africa/Dar_es_Salaam by default).

## Errors

| Code | When |
| --- | --- |
| `no_such_checklist`, `no_such_inspection`, `no_such_action` | not in this place |
| `checklist_retired` | an inactive checklist starts no inspections |
| `inspection_submitted`, `not_your_inspection` | only the inspector answers, until it is submitted |
| `inspection_not_finished` | an item is still unanswered |
| `action_done`, `action_verified`, `action_not_done` | the action isn't in the right state |
| `verify_someone_elses_action` | whoever did an action doesn't verify it |
