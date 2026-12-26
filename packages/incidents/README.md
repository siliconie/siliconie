# siliconie-incidents

Accidents and near misses at any workplace: a building site, a factory, a school, a clinic, an event.

- **Reporting.** Any member of the place reports what happened with `incidents.mine.report`, or staff report it
  for them: the kind (injury, near miss, property damage, environmental, dangerous occurrence, security, ill
  health, other), the severity (minor to fatal), when and where, what happened and what was done straight away,
  what it was about (a site, a vehicle), the people involved with their injuries, treatment and days off work,
  and photos. It is numbered like INC-2026-00001. Whoever reported it follows how it stands, but doesn't see the
  investigation.
- **Must it be reported?** An incident is marked for the authorities when it is serious or worse, a dangerous
  occurrence, someone went to hospital or died, or someone is off work more days than the place's threshold
  (`incidents.report_after_days`, 3 by default). Once marked it stays marked. Staff record when it was reported,
  to whom, and their reference.
- **Investigation:** a lead (told when chosen), the findings, the root cause (people, equipment, process,
  environment, materials, management, other) and the causes behind it.
- **Actions** with an owner from the place and a due day; the owner is told and finishes theirs with
  `incidents.mine.done`.
- **Closing** needs every action done; a serious or reportable incident also needs findings and a root cause,
  and a reportable one needs the report to the authorities recorded. Whoever reported it is told.
- **Figures** for a period: incidents by kind and severity, near misses, lost-time incidents and days lost, open
  and reportable ones, root causes, and the lost-time injury frequency rate per million hours when the hours
  worked are given.
- **Roles:** a **Safety officer** handles incidents, as do owners and managers. Everyone at the place can report.

## Errors

| Code | When |
| --- | --- |
| `no_such_incident`, `no_such_incident_action` | not in this place |
| `not_your_place` | only members of the place report there |
| `incident_closed`, `incident_action_done` | nothing more to do |
| `incident_actions_open`, `incident_not_investigated`, `incident_not_reported` | not ready to close |
