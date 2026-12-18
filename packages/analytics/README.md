# siliconie-analytics

What people look at, search for and do on the platform, kept with their consent, rolled up into reports, and turned
into recommendations.

- **Collecting.** Browsers send batches of events to `analytics.collect`: page views, impressions, clicks, searches,
  views of things, forms and errors. Routes keep their shape (`/listing/:id`), text is scrubbed of emails, phone
  numbers and ids, and the user agent is reduced to the kind of device, browser and system. Resent batches count once.
- **Consent.** `essential` keeps only counts, with nothing linking them to a browser or a person. `analytics` keeps a
  history under a pseudonymous key, never a person's id. `personalisation` also lets that history shape what the
  person is shown. Do Not Track and Global Privacy Control mean `essential`. Choosing `essential` deletes the history.
- **What packages saw.** Purchases from commerce, likes, saves, ratings, follows and shares from engagement, and
  subscriptions are recorded by the server, under the listing they belong to.
- **Every night** (`analytics.nightly`): yesterday and today counted per thing and per search, the pairs of things
  people view or buy together, and raw events older than `analytics.raw_days` pruned.
- **Recommendations.** `analytics.trending`, `analytics.similar` and `analytics.recommend`; surfacing's `for_you`
  and `similar` feeds use them where analytics is installed.
- **Reports.** `analytics.place.report` for a place's staff, `analytics.platform.report` and `analytics.export` for
  the platform's analysts, and experiments with `analytics.experiment.*`.

Run `siliconie_analytics_install` once after installing, to schedule the nightly job.
