# siliconie-sitelogs

A daily diary for each site: a building site, a farm, a field team, an event being set up.

- **Sites** belong to a place, with a code, an address, a project in `projects` if there is one, and whoever
  runs it. A closed site takes no new logs.
- **A log is one site's day:** the weather morning and afternoon, rain and temperature; who was on site by trade
  and company; equipment and its working and idle hours; the work done; deliveries; visitors; delays with their
  cause and hours; notes; photos (file ids from `storage`). There is one log per site per day, and a day that
  hasn't come yet can't be logged. Days count in the place's time zone (`sitelogs.time_zone`, Africa/Dar_es_Salaam
  by default).
- **Signing.** Whoever ran the site signs the log once it says who was there or what was done. Someone else
  countersigns it, or sends it back with a reason, and the signer is told. A countersigned log never changes;
  remarks are added under it instead.
- **A period's summary:** days logged and the days missing, man-days by trade, equipment and idle hours, delay
  hours by cause, and rain.
- **What other packages know about the site.** Where `inspections` and `defects` are installed, the period summary
  (`sitelogs.log.list`) also shows, under `about`, the site's inspections (how many, passed, average score, open
  actions) and defects (raised, closed, open, overdue). Any package can add its own with
  `siliconie.sitelogs.interface.sites.AboutSite`.
- **Roles:** a **Site manager** writes and signs logs, a **Supervisor** countersigns or sends them back; owners and
  managers also set up sites.

Staff use `sitelogs.site.*`, `sitelogs.log.*` and `sitelogs.waiting`.

## Errors

| Code | When |
| --- | --- |
| `no_such_work_site`, `no_such_log` | not in this place |
| `site_closed` | the site takes no new logs |
| `log_signed`, `log_countersigned` | only a draft changes |
| `log_not_signed`, `log_is_a_draft` | countersign a signed log; remark on one |
| `log_is_empty` | nothing to sign |
| `countersign_someone_elses_log` | the signer can't countersign their own log |
