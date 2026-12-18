# Analytics: collecting behaviour for reports, recommendations and later analysis

Status: plan, nothing built. Written after reading the old services `capabilities/core/analytics` (about 3,000
lines: ingestion, normalisation, validation, rollups, reports, funnels, intents, privacy) and checking what the
framework records today.

## 1. What the framework has now

- **The audit log** (kernel): every command, every refusal, and now platform staff's reads inside places. It answers
  "who did what", for accountability. It is not built for behaviour: no page views, no sessions, no time spent,
  nothing anonymous, and it should not be queried by recommendation jobs.
- **Domain events** (kernel bus): `commerce.order.paid`, `surfacing.listing.*`, `thread.message.sent`... They say
  what happened in the business, after it happened, with ids only.
- **Counters inside packages**: surfacing counts listing opens and uses engagement's likes, saves and ratings for
  ranking; commerce counts sales. Each keeps its own, and nothing joins them per person.

So there is no single, privacy-safe record of what people look at, search for, skip and come back to, which is what
reports, funnels and recommendations need.

## 2. What the old code got right (keep)

1. **A small, fixed vocabulary** of browser events (page_view, page_leave, heartbeat, impression, click,
   interaction, form_start/submit/abandon, rage_click, dead_click, error, api_call), each with an allow-list of
   properties. Unknown properties are dropped; wrong shapes reject the event with a reason.
2. **Privacy enforced on the server, not trusted from the client**: routes reduced to their shape (`/orders/:id`),
   queries and fragments dropped, messages scrubbed of emails, ids and long numbers, the user agent reduced to device,
   browser and OS and then discarded. Components are named by developer ids, never by the text they show.
3. **Identity from the session only**: the actor comes from the signed-in request, never from the body; a container
   id is kept as a claim plus a `container_verified` flag, true only when the actor really is a member there.
4. **Idempotent batches**: events have ids, retries count once, one bad event rejects only itself, sessions cannot
   be taken over by another visitor.
5. **Visitor → account link**, so browsing before sign-in joins the account, and erasure follows it.
6. **Additive rollups** (daily page, component, error facts; hourly traffic; API latency histograms that add up),
   monthly partitions with a default partition, and pruning raw events only after their day was rolled up.
7. **Server-side intents**: what a request *meant* ("order placed"), recorded when it succeeds, not just clicks.
8. **Do Not Track and Global Privacy Control** honoured; collection switchable and sampled from settings.
9. **Funnels and retention cohorts** over sessions or visitors.

## 3. What it lacked (insights), and the fix in this plan

| Gap in the old code | Why it matters | Fix |
|---|---|---|
| Events are about pages and components, not **things**: nothing says "viewed listing X", "searched rice", "added variant Y". | Recommendations need person × item interactions. | A typed **subject** on every event (`surfacing.listing`, `inventory.item`, `thread.thread`...) through the kernel's type registry, plus a fixed list of **actions** (view, search, impression, add_to_cart, purchase, like, save, share, rate, follow, skip, dwell). |
| Intents came from URL rules (method + route). | Our API has no routes per action; operations are named. | Intents come from the **kernel**: a successful operation becomes an `op` fact by its name, and packages map their **domain events** to interactions (an `analytics.source` plug-in per package), so `commerce.order.paid` becomes `purchase` of each line's item with its value. |
| No consent model beyond DNT. | Tanzanian and EU law; trust. | Per-person **consent levels**: `essential` (counts without ids), `analytics` (pseudonymous), `personalisation` (used for recommendations). Kept by identity's preferences; the tracker and the server both honour them. |
| Ids kept in raw facts for ever, by person. | Re-identification risk. | Facts carry a **pseudonymous subject key** per person (keyed hash with a platform secret, rotatable), not the person id; the person id is only in the link table, so erasure is one delete and a key rotation unlinks history. |
| No search analytics. | Zero-result searches and query → click are the cheapest wins for a market. | `search` facts with the normalised query (lowercased, numbers and emails scrubbed, capped), result count and the position clicked. |
| Reports only for the operator. | Places want their own numbers. | **Per-place reports** (visits, top listings, conversion, search terms that found them), drawn only from verified facts of that place; the platform sees all. |
| Rollups only, no features for models. | Recommendations need per-person and per-item features. | Nightly **feature tables**: per item (views, buyers, conversion, co-views), per person-key (categories, price band, recency), and **co-occurrence** (bought together, viewed together), which surfacing reads for "similar" and "for you". |
| No experiments. | Ranking changes need measuring. | **Assignments to variants** (A/B) with exposure facts, and the result read off the same facts. |
| No export for heavy analysis. | Later data science, warehouse. | **Daily export** of facts (Parquet or CSV through `storage`) and a stable schema, so a warehouse or notebook can load them; nothing personal beyond the pseudonymous key. |
| Bots counted as people, or dropped silently. | Skewed numbers. | Bot flag kept per session; bots excluded from reports and features, counted separately. |

## 4. Packages

One package now, with clear seams so heavy parts can move out later:

**`analytics`** (tier: domain, categories: insights.analytics)

- **Collect**
  - `analytics.collect` (anonymous allowed, rate-limited): a batch of browser events from any app, with a visitor id
    and session id. Validation, normalisation and the allow-lists from the old code, plus `subject`.
  - Kernel hook: every successful operation recorded as an `op` fact (name, audience, place, duration, outcome)
    without its input. Sampled, buffered in memory and written in batches like the old request recorder.
  - `analytics.source` contract: packages turn their domain events into interactions. First plug-ins: surfacing
    (listing opened, search), commerce (cart add, order paid, return), engagement (like, save, share, rate, follow),
    thread (message sent, no content), subscriptions (started, cancelled), paylink (contributed).
- **Store**
  - `analytics_event` (raw, monthly partitions, kept 90 days by default), `analytics_session`, `analytics_visitor_link`.
  - Daily and hourly rollups (additive), `analytics_item_daily`, `analytics_search_daily`.
  - Feature tables: `analytics_item_features`, `analytics_person_features`, `analytics_pair` (co-occurrence).
- **Use**
  - Reports: platform (`platform` audience) and per place (`manage`): overview, pages, search terms, top items,
    funnels, retention, errors, API performance.
  - `analytics.api`: for other packages, `recommend(person, space, limit)`, `similar(subject, limit)`,
    `trending(place|space)`, read from the feature tables. Surfacing's "for you" and "similar" feeds switch to them.
  - Experiments: `analytics.experiment.*` and `analytics.api.variant(person_or_visitor, experiment)`.
- **Privacy**
  - Consent levels respected at collection and again at use (no personalisation without that level).
  - Personal data export and erasure through the visitor link; key rotation setting.
  - Retention settings for raw events and facts; pruning only after a day is rolled up.
- **Web**
  - A small tracker in each app's `lib/analytics.ts`: page views, impressions of listing cards, clicks with
    component ids, search, dwell; batched every few seconds and on page hide; honours DNT, GPC and consent.

## 5. Order of work

1. The package: collection, validation and normalisation, sessions and visitor links, consent, personal data.
2. Kernel op facts and the first `analytics.source` plug-ins (surfacing, commerce, engagement).
3. Rollups, partitions and pruning; platform and place reports.
4. Feature tables and `recommend` / `similar` / `trending`; surfacing uses them.
5. Tracker in Alpha Market, then the other apps.
6. Experiments and the daily export.

## 6. Decisions to confirm

1. One `analytics` package now, splitting recommendations out later (recommended: yes).
2. Pseudonymous keys in facts instead of person ids (recommended: yes).
3. Raw events kept 90 days, rollups and features kept until erased (recommended: yes).
4. Personalisation only with explicit consent; anonymous trending for everyone else (recommended: yes).
