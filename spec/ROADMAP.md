# Roadmap and handoff

Read this first. It says where everything is, how to run it, the rules the work follows, what is built, and what
to do next, so you can start without reading the whole codebase. Written 2026-12-14, after framework commit 06dfc29.

## 1. The pieces

| Folder (all under `D:\apps\siliconie`) | What | Git |
| --- | --- | --- |
| `framework` | The Siliconie Framework: 30 Python/Django packages under `packages/` | GitHub `siliconie/siliconie`, `main`, CI on push |
| `alpha` | Alpha: the platform backend (`backend/`) and its staff web app (`web/`) | local only |
| `form` | Siliconie Form: form builder app, own backend + web, same database as Alpha | local only |
| `alphapay` | AlphaPay: payment links, Pay For Me, subscriptions, invoices; own small backend + web, same database | local only |
| `alphachat` | Alpha Chat: chats on engagement + thread + realtime (web only, Alpha's backend) | local only |
| `alphamarket` | Alpha Market: marketplace, shops, orders, delivery (web only, Alpha's backend) | local only |
| `alphatenders` | Alpha Tenders: bills, tenders, bids, approvals, contracts and claims, for buyers and contractors (web only, Alpha's backend, port 5186) | local only |

Old code, **read-only reference**, never change it: `D:\halasoftware\services.halasoftware.com`,
`D:\halasoftware\sysc-packages`, `D:\halasoftware\syscadmin.halasoftware.com`.

Plans live in `framework/spec/plans/`:

- `legacy-coverage.md`: **what is left from the old system and in which order.** 31 of its 50 core
  capabilities and all 15 platform domains are covered; phase 1 (`payroll`, `verification`, `fx`, `rewards`,
  `search`, ratings in `engagement`, a contact form in `cases`) is built, phase 2 is next.
- `types-and-inheritance.md`: packages as classes. **The current work.** Read it before step 3 below.
- `version-control.md`: structured content with a history. `versions`, `merging`, `proposals`, `forks`,
  `links` and `sharing` are built. Next: install them in an app, with screens. No app has them yet.
- SonicPesa's move onto the platform (`D:\apps\siliconie\sonicpesa\MIGRATION.md`): `credit` (customers
  who buy now and pay later), `pos` (the till) and `wallet` (money people keep on the platform) are built. Next: the
  Dart SDK output, then SonicPesa's own backend.
- `inventory-and-surfacing.md`: findings from the old code and the design of inventory, surfacing, commerce,
  logistics (all built).

### Framework packages

| Group | Packages |
| --- | --- |
| Core | `kernel` (0.3.6), `actor` (0.1.3), `identity` (0.1.5), `service` (0.1.0), `container` (0.1.10), `authority`, `http`, `realtime` |
| Places and work | `geo` (0.1.0), `tracking` (0.1.0), `assets` (0.1.0), `roster` (0.1.0), `pricing` (0.1.0), `routing` (0.1.0), `documents` (0.1.0), `settlement` (0.1.1), `claims` (0.1.2), `schedules` (0.1.1) |
| Files and messages | `storage` (+ `local_disk`, `s3_store`), `notifications` (+ `firebase_push`, `smtp_mail`, `spacemail`, `nextsms`) |
| Money | `payments` (+ providers `azampay`, `selcom`, `vodacom`, `flutterwave`, `gateway`), `finance` (0.1.2), `paylink`, `subscriptions`, `billing`, `credit` (0.1.0), `pos` (0.1.0), `wallet` (0.1.0) |
| People and content | `form`, `engagement`, `thread` |
| Version control | `versions` (0.1.4), `merging` (0.1.1), `proposals` (0.1.1), `forks` (0.1.0), `links` (0.1.1), `sharing` (0.1.0) |
| Buying work | `boq`, `approvals`, `scoring`, `credentials`, `tender`, `contracts` |
| Market | `inventory`, `surfacing`, `commerce`, `logistics`, `freight`, `customs`, `warehouse` |
| Customers and staff | `contacts` (0.1.0), `activities` (0.1.0), `cases` (0.1.0), `pipelines` (0.1.0), `positions` (0.1.0), `employment` (0.1.0), `skills` (0.1.0), `leave` (0.1.0), `attendance` (0.1.0), `goals` (0.1.0), `appraisals` (0.1.0), `hiring` (0.1.0), `training` (0.1.0), `compensation` (0.1.0); HR done, payroll runs next (`spec/plans/crm-and-hr.md`) |

Every package has the same shape: `src/siliconie/<name>/{domain,application,infrastructure,interface}`,
`manifest.py`, `messages.py` (English texts for error codes; the only Swahili catalogue is the kernel's
`locale/sw`, and manifest templates carry their own Swahili), `migrations/`, `tests/`. To learn the pattern, read one
small recent package end to end: `billing` or `logistics`.

### Apps

The five web apps (`alpha/web`, `form/web`, `alphapay/web`, `alphachat/web`, `alphamarket/web`) share one layout:
an npm workspace with `apps/<app>` (React + Vite + TanStack Query) and `packages/` (design system, generated SDK).
AlphaPay, Alpha Chat and Alpha Market were each started by copying the previous app, so their `lib/`,
`components/` and `features/places/` look alike.

## 2. Running things

### Database for tests

Tests need PostgreSQL. The local credentials are in `D:\halasoftware\services.halasoftware.com\.env`
(`DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_PASSWORD`). **Never print them.** Make this helper in your own scratch
folder and run commands through it:

```python
# with_pg.py: run a command with PGHOST/PGPORT/PGUSER/PGPASSWORD from the old project's .env
import os, subprocess, sys
from dotenv import dotenv_values

e = dotenv_values(r"D:\halasoftware\services.halasoftware.com\.env")
env = dict(os.environ, PGHOST=e.get("DB_HOST", "127.0.0.1"), PGPORT=e.get("DB_PORT", "5432"),
           PGUSER=e.get("DB_USERNAME", ""), PGPASSWORD=e.get("DB_PASSWORD", ""))
sys.exit(subprocess.run(sys.argv[1:], env=env).returncode)
```

### Commands (Git Bash)

```bash
cd /d/apps/siliconie/framework
PY="$(pwd -W)/.venv/Scripts/python.exe"; W=<path to your with_pg.py>
"$PY" $W "$PY" tools/run_tests.py kernel        # one package; no argument = all 44 (~7 min)
"$PY" tools/check_metadata.py                    # manifests: summaries, categories, tags
"$PY" tools/compile_messages.py --check          # message texts compile and agree across packages
"$PY" -m pyflakes packages/<name>/src packages/<name>/tests
gh run list --limit 1                            # CI after a push
```

Alpha's backend: `cd alpha/backend; export ALPHA_DEBUG=1; "$PY" $W .venv/Scripts/python.exe manage.py test tests`.
Its setup commands (`alpha_chat_install`, `alpha_market_install`, `siliconie_authority_install`,
`siliconie_container_install`) are safe to run again; run them after installing a new package.

Web apps: `npm.cmd run check` in the app's `web/` folder (tsc, eslint, prettier, vitest). After a backend
operation changes, regenerate the SDK the same way the earlier "Regenerate the client SDK" commits did.

Dev servers are in `alpha/.claude/launch.json` (not committed): `alpha-api` (8000, Daphne), `alpha-worker`,
`alpha-web` (5180), `form-api` (8001), `form-web` (5181), `alphapay-api` (8002), `alphapay-web`
(http://alphapay.localhost:5182), `alphachat-web` (http://alphachat.localhost:5183), `alphamarket-web`
(http://alphamarket.localhost:5184). Each app on its own host name keeps its own sign-in cookie.

Test people: `form/TEST_MEMBER.local.md` (Amina) and `alphachat/TEST_MEMBER2.local.md` (Juma). Both gitignored.
Use them to sign in on localhost; never paste their passwords anywhere else. Alpha's staff sign-in needs the
owner's authenticator app, so ask them to sign in.

## 3. Rules

**Package code**

- Four layers. `domain` uses only the standard library. `application` must not import `infrastructure` or
  Django. `interface` must not import `infrastructure`. Each package's `LayerTests` checks this.
- Other packages are used only through their `interface` (usually `interface/api.py`), or through contracts and
  plug-ins. Never import another package's models.
- Manifest `summary` at most 120 characters; `categories` from `kernel/taxonomy.py`; a tag may not repeat a
  category.
- A message code used in two packages must have the same text in both.
- The kernel stays free of business words (no customer, invoice, order).
- Python lines at most 120 characters; web lines at most 100. Every new `t('...')` string in a web app needs a
  Swahili entry in its `i18n/sw.ts`, or `tsc` fails.
- Bump a package's version (pyproject + `__init__`) when its interface changes, and raise the `requires` of
  packages that need the change.
- Git has `autocrlf=true`. Files copied between apps can come out CRLF and prettier then fails; convert with
  `sed -i 's/\r$//'`.

**Working with the owner**

- Commit only when tests pass, `git commit -s`, with explicit paths in `git add`. End messages with the
  co-author line your tool adds. Push the framework and check CI; the apps are local git only.
- Ask first before: release tags, deploys, creating a GitHub repo, or creating a new app folder.
- Don't change real user data. Test data on localhost is fine and has been approved.
- Never print secrets: database passwords, API keys, sign-in codes, test passwords.
- The owner writes short instructions ("What's next in the plan?", "lets do 2 and 4") and expects plain-language
  reports: what changed, what was tried, what was not, then one question about the next step.

**Direction the owner has set**

- Siliconie Form shares Alpha's database, master key and cache.
- Payments: no MaiPay. Order of work was business containers, AlphaPay, approval forms, pay question, Pay For Me
  from forms, subscriptions; all done.
- Conversations between people (build requests, form answers) go through the `thread` package, not
  feature-specific notes.
- Packages are being reshaped as classes: bases that others extend and implement, to **any depth**.

## 4. What is built

Everything below is committed. The framework is pushed and CI passed on 06dfc29.

| Area | State |
| --- | --- |
| Places (containers), kinds, templates, licences, build requests with approval forms | Done; build requests use a thread |
| Forms, including a pay question and Pay For Me from an answer | Done |
| Payments, PayLink (links with sign-in and payer form options, Pay For Me), subscriptions, billing (invoices, instalments, Pay For Me) | Done; no real payment ever made locally (no provider keys) |
| Engagement (reactions, ratings, follows, bookmarks, mentions, reports, stickers), thread (direct, group, subject threads, attachments), realtime (WebSocket over Channels) | Done; tried with two people |
| Storage limits for each kind of upload | Done |
| Inventory, surfacing (search, feeds, storefronts), commerce (cart, orders, returns, reviews), logistics (carriers, zones, riders, shipments, tracking) | Done; Alpha Market tried end to end, payments recorded by hand |
| Kernel types and inheritance (`siliconie.kernel.hierarchy`) | Done in 0.3.3 |
| Actor base: `actor` package, identity on it, kind checks by type, no legacy kinds | Done (section 5) |

### The kernel's type system, in short

- `Manifest(types=[TypeSpec(...)], implements={...}, permission_parents={...})`.
- `TypeSpec(name, extends="", abstract=False, hooks="", version=1, parent_version=None, summary="")`. A dotted
  name must start with the package's name; a name without a dot is free but unique.
- `types.lineage / is_a / kinds / descendants / hooks / resolve(contract, type) / traits / implementers /
  covering / actor_kinds`. `resolve` finds the plug-in whose class sets `type = "<name>"`, trying the type, then
  its parent, and so on up.
- Checked after all packages load (`packages.check_types`): parents exist and are required, no circles, parent
  versions match, concrete types have their hooks, traits have plug-ins.
- `@event("person.created", extends="actor.created")`: the class must subclass the base event's class; the base's
  listeners hear it.
- `authorize` and `visible` try a permission, then the ones it falls under.
- `ActorRef` accepts `system`, `anonymous` and the concrete subtypes of `actor`; `ActorRef.is_a(base)` checks a
  kind against the tree.
- `siliconie.kernel.conformance.TypeConformance`: bases extend it; subtype packages run it.
- Example of all of it: `packages/kernel/tests/sample/manifest.py` and `packages/kernel/tests/test_hierarchy.py`.

## 5. The actor base (done)

Done in framework commits 5826c50, d7ddc36 and 832c5e5, and one commit in each of Alpha, Form and AlphaPay;
the local database `siliconie_alpha` is migrated.

- **`actor` package (0.1.1).** Abstract `actor`; concrete `person`, `organisation` and, until it has its own
  package, `service`. Tables: `actor_actor` (kind, display name, avatar, status, created), `actor_handle` (one
  namespace for every kind), `actor_organisation` (`represents_kind`, `represents`). Hooks through the
  `actor.kind` contract: `can_sign_in`, `on_create`, `created`, `describe`, `on_archive`, `on_erase`,
  `personal_data`. Events must start with the package's name, so kind events are `actor.person.created` and
  `actor.organisation.created`, both extending `actor.created`; also `actor.changed`, `.archived`, `.restored`,
  `.erased`. Operations `actor.show`, `actor.search` (members), `actor.list`, `actor.archive`, `actor.restore`
  (platform). `ActorConformance` in `siliconie.actor.conformance`. `interface.api` adds `sync`,
  `claim_handle`, `release_handle`, `handles`, `matching` for the package that keeps a kind.
- **Identity on actor (0.1.3).** `identity_person` keeps only locale, time zone, created and closed. Name,
  avatar and status are on `actor_actor`; handles and represented actors were moved and identity's tables
  dropped (migration 0005, reversible, ids kept). Each service account is also an actor of kind `service`.
  Identity's store reaches actor only through its interface, so `identity.interface.api` answers as before
  (a represented actor's `kind` is still what it stands for, such as `container`). Tests make people with
  `siliconie.identity.testing.make_person`; every settings that installs identity installs actor first.
- **Kind checks.** `ActorRef.is_a(base)` (kernel 0.3.5). Every `kind == "person"` / `"service"` check uses it,
  or `types.kinds("person")` for identity's summaries; each package touched requires kernel 0.3.5.
- **No legacy kinds.** `LEGACY_ACTORS` and `refs.ACTOR_KINDS` are gone: the accepted kinds are `system`,
  `anonymous` and the concrete types below `actor`. A platform without the actor package accepts only those two;
  the kernel's sample test package declares `actor > person` for the kernel's own tests.
- **Apps.** Alpha, Form and AlphaPay install `siliconie.actor`. A backup of the four identity tables as they were
  before migration 0005 was taken locally (outside the repos) before migrating.

Not done: `agent` and `device` packages, and moving `service` out of `actor` into its own package. People
listing for staff (`identity.person.list` with a name or status filter) now asks actor for matching ids first;
fine at today's size, worth a joined query later.

## 6. After actor

In the plan's order (details in `types-and-inheritance.md`, "Other bases", "Traits", "Order of work"):

1. ~~Declare container kinds as types under `container`~~ (done, container 0.1.7). `container` is an abstract
   type with the hooks contract `container.kind` (`on_create`, `on_status`, `describe`); container declares
   `container.platform` and `container.organisation`, and Alpha (its own manifest, `alpha/manifest.py`) declares
   `alpha.shop` and `alpha.community`. A kind's plug-in also says how it is set up (code, name, root, isolates,
   parents, defaults); `siliconie_container_install` and `api.sync_kinds()` write declared kinds into the kind
   table, keeping what staff changed (name, defaults, placement). Staff may still add kinds at runtime; such a
   kind takes the hooks of the nearest declared kind above it, else the base's. `ensure_kind` stays only for
   kinds no package declares. No subtype tables yet: no kind needs its own data.
2. ~~Declare the traits that already worked through contracts~~ (done, kernel 0.3.6). Owners declare their things
   as types (`container.build`, `form.response`, `inventory.item`, `thread.thread`, `thread.message`,
   `surfacing.listing`, `surfacing.storefront`); thread and surfacing say which implement `engagement.target`,
   `thread.subject` and `surfacing.source` (through an `Integration` for form and inventory). Engagement, thread
   and surfacing find plug-ins with `types.serving`, so an undeclared type is refused.
3. ~~Cleanup~~ (done): unused imports gone (re-exports keep their `noqa`), container's duplicate `Builds.page`
   removed, every Python line within 120 characters, identity's filtered people list is one query (actor's
   `matching` is lazy), AlphaPay's `PLATFORM_KIND` renamed. The two `organisation` codes are kept and explained
   in the plan's decisions.
4. ~~`service` as its own package~~ (done, service 0.1.0, tier supporting). Service accounts, their API keys and
   the `Key sk_...` check moved out of identity (identity 0.1.5 keeps personal `pat_` tokens) and the `service`
   type out of actor (0.1.3, which now offers `siliconie.actor.interface.kinds.ActorKind` to kind packages).
   Operations are `service.account.create/list/disable` and `service.key.issue/list/revoke`; permissions
   `service.account.manage/read`, `service.key.manage`; events `service.key.issued/revoked`; setting
   `service.key.max_lifetime`. Migration `service 0001` copies identity's rows with their ids, and keys keep their
   digests, so issued keys still work; `identity 0006` then drops identity's tables, and refuses to while there are
   accounts and the service package is not installed. Gateway (0.1.2) reads accounts through `service`. Alpha,
   Form and AlphaPay install it (they share one database); Alpha's Gateway screen uses the new names, and the
   three apps' client SDKs were regenerated (Alpha's had not been since kernel 0.3.2). `agent` and `device` wait
   until AI and tracking need them.
5. The reusable logistics bases and traits, designed earlier in this conversation:
   - packages: `geo` (addresses, regions, distance), `assets` (vehicles, vessels, aircraft, machines), `roster`
     (crews, shifts), `schedules` (timetables with capacity), `routing` (trips with several stops),
     `tracking` (milestones, live positions), `pricing` (rate cards, surcharges), `documents` (numbered
     documents, proof of delivery), `claims`, `settlement` (payouts, cash on delivery);
   - logistics-only: `freight` (sea and air bookings), `warehouse`, `customs`;
   - modes (road, sea, air, rail) are subtypes of a `leg` base, not packages.
   Suggested order: ~~geo and tracking~~; ~~assets, roster, pricing~~; ~~routing and documents~~; ~~settlement and
   claims~~; ~~schedules and freight~~; ~~warehouse and customs~~ (all done).
   - ~~`geo`~~ (done, 0.1.0, supporting): addresses checked one way (`geo.address`, `geo.public`), distance and
     a bounding box, areas a service covers (regions and districts, or a circle round a point; `geo.covers` says
     how closely one fits), and an address book per person (`geo.address.list/add/update/remove`, up to 50, one
     default). Commerce (0.1.1) and logistics check addresses with it; surfacing (0.1.2) measures with it;
     logistics picks a zone with `geo.covers`.
   - ~~`tracking`~~ (done, 0.1.0, supporting): milestones that a thing's package records
     (`tracking.record`), and live positions that whoever the package allows reports
     (`tracking.position.report`; one kept every 5 seconds at most, for `tracking.position.keep`, 30 days).
     A package makes a type trackable by declaring it implements `tracking.subject` and plugging in a
     `Subject` (its place, who may follow it, who may report, whether it is moving). People follow with
     `tracking.milestone.list` and `tracking.position.show`. Logistics (0.1.1) declares `logistics.shipment`:
     its steps are milestones (migration `logistics 0002` copied the old steps with their ids and dropped
     `logistics_step`), the driver reports where it is while it is with them, and the shop, carrier and
     recipient see it; the public tracking page shows no position. Live pushes to a map are not built yet
     (clients ask `tracking.position.show`).
   - ~~`assets`~~ (done, 0.1.0, supporting): what a place works with. Kinds are types under `assets.asset`
     (`assets.vehicle`, `assets.vessel`, `assets.aircraft`, `assets.machine`; a package adds its own), each with
     an identifier (plate, registration, serial), how it moves, capacity (kg, cubic metres, seats) and a state
     (available, in use, maintenance, retired). `assets.asset.list/show/create/update`.
   - ~~`roster`~~ (done, 0.1.0, supporting): a place's crew (members only, once each; taking someone off keeps
     the record), their skills (`driver`, `captain`...), and shifts (at most 24 hours, never overlapping, maybe
     with an asset). `roster.crew.*`, `roster.shift.add/list/cancel`; people see theirs with `roster.shift.mine`.
   - ~~`pricing`~~ (done, 0.1.0, supporting): rate cards. A rate is for a service (`logistics.delivery`) in a
     `geo` area, with a base, per kilogram begun, per kilometre, surcharges (amount or percent), a minimum, and
     free above a value. `pricing.quote` takes the closest-fitting area, then the cheapest, and lists the lines.
   - Logistics (0.1.2) now keeps its drivers in roster (crew with the skill `driver` and their mode), its
     vehicles in assets and its zones in pricing; its own operations and screens did not change. Migration
     `logistics 0003` copied them with their ids (shipments still point at the same driver and vehicle) and
     dropped `logistics_driver`, `logistics_vehicle` and `logistics_zone`. Quotes go through `pricing.quote`,
     so a carrier may also price by circle, distance or surcharge through `pricing.rate.*`.
   - ~~`documents`~~ (done, 0.1.0, supporting): numbered documents a place issues about something
     (`subject_type`, `subject_id`): kinds are types under `documents.document` (`proof_of_delivery`,
     `delivery_note`, or a package's own). Numbers run per place, prefix and year (`POD-2026-000017`); files are
     storage uploads for `documents.file`; a document is never changed, only voided with a reason.
     `documents.document.list/show/void`; packages issue through the api.
   - ~~`routing`~~ (done, 0.1.0, supporting): trips with ordered stops (pickup, dropoff, visit), a crew member
     (roster) and an asset. `optimise` puts pick-ups first, then each stop nearest the one before; the length is
     measured between stops with points. Stops are arrived at, done or skipped (with a reason); the first one
     starts the trip and the last finishes it. Staff use `routing.trip.*`; the person going uses
     `routing.trip.mine` and `routing.stop.record`; events `routing.stop.recorded`, `routing.trip.finished`.
   - Logistics (0.1.3): delivering issues the carrier's proof of delivery (number on the shipment's `proof`,
     with the picture: `logistics.delivery.picture` / `logistics.shipment.picture` start the upload).
     `logistics.trip.plan` gives several shipments to one driver and plans their trip; each shipment's pick-up
     and drop-off stops move on as it is picked up, delivered, failed or cancelled.
   - ~~`settlement`~~ (done, 0.1.0, supporting): what places owe each other. Packages record entries
     (`api.owe`, once per kind and source; `api.withdraw` before payout); entries between two places in one
     currency net off (`settlement.balance.list`, `settlement.entry.list`). The place that owes pays the net
     (`settlement.payout.create`): cash, bank or other is recorded as paid; mobile money goes through payments
     (purpose `settlement.payout`) and counts on `payments.payment.succeeded`, giving its entries back on failure.
   - ~~`claims`~~ (done, 0.1.0, supporting): claims for lost, damaged or late goods, against the place that
     answers, by a person or for a place, with evidence uploaded through storage (`claims.evidence.upload`).
     A package makes its type claimable with a `claims.subject` plugin (who answers, who may claim, at most how
     much). The place approves (all or less) or rejects saying why (`claims.claim.decide`); event
     `claims.claim.decided`. People see theirs (`claims.claim.mine`), shops theirs (`claims.claim.filed`).
     0.1.2: a claim keeps how people know its subject (`subject_label`: a tracking code, a bill number), and a
     place records paying a person's approved claim (`claims.claim.pay`, event `claims.claim.paid`); a place's
     claim is settled through balances instead.
   - Logistics (0.1.4): a shipment may carry cash to collect (`collect`); delivering it needs `collected`. On
     delivery by another place's carrier, the carrier owes the shop the cash and the shop owes the carrier the
     fee (settlement). Shipments are claimable: against the carrier, by the shop's staff or the recipient, up to
     the goods' value; an approved shop claim is owed by the carrier. Migration `logistics 0004` adds `collect`.
   - ~~`schedules`~~ (done, 0.1.0, supporting): timetables with capacity. A place runs a service (`freight.sea`,
     `ferry.passenger`...) on set weekdays and times in its time zone; each run is a departure that carries so
     much (`kg`, `m3`, `seats`). Departures are made from timetables when their days are asked for (at most 62
     days at once), or added by hand; cancelled or departed ones take no more holds. Packages hold capacity
     (`api.hold`, `api.release`); anyone finds public departures between regions with room
     (`schedules.departure.search`).
   - ~~`freight`~~ (done, 0.1.0, domain): sea and air freight booked on `freight.sea` / `freight.air` departures.
     The shipper books space (held on the departure); the carrier confirms with a charge and a bill number (BL...
     or AWB...) or rejects; then records loaded, departed, arrived, released. Once loaded, the shipper owes the
     charge (settlement). Bookings are claimable against the carrier, up to the goods' value. Anyone tracks by
     bill number (`freight.track`), without names, cargo or money.
   - ~~`customs`~~ (done, 0.1.0, domain): declarations a clearing agent makes for a client. The agent keeps its
     own tariff (`customs.tariff.*`: duty, excise and VAT per HS prefix, longest match wins; working figures,
     not an official tariff). Lines carry HS code, origin and value; freight and insurance are shared over them
     by value; duty on the customs value, excise on that plus duty, VAT on all three. Draft → submitted (every
     code needs a rate) → maybe held → assessed with customs' entry number (maybe other duties) → cleared, or
     withdrawn. On assessment the client owes the agent the duties and its fee (settlement). Event
     `customs.declaration.cleared`. Clients see theirs (`customs.declaration.mine`).
   - ~~`warehouse`~~ (done, 0.1.0, domain): storage for others. Locations (rack, floor, cold, bonded); goods
     received for a client as lots (maybe with a handling charge owed through settlement), moved (part of a lot
     becomes its own), counted; every change kept as a movement. Clients see their goods
     (`warehouse.stock.mine`) and ask for releases, which reserve the goods until dispatched (maybe with a
     charge) or cancelled. Goods received with a declaration not yet cleared stay in a bonded location, held,
     until `customs.declaration.cleared`.
6. ~~Make commerce sell any `offer`~~ (done, commerce 0.1.4): `commerce.offer` is a contract on a type; inventory
   variants and subscription plans implement it (`subscriptions.plan` through an integration), so the cart takes
   `offer_type` and `offer`. A plan bought is paid as credit and starts the buyer's subscription; plans cannot be
   sent back. Surfacing lists public, paid, active plans like items (their `action` names the offer). A ticket
   or other offer only needs its package to implement `commerce.offer`.

## 7. Known gaps

- No real provider has run locally: a provider's sandbox keys (e.g. AzamPay) are needed for a test business. For
  trying things, the `testpay` package (development only: `ALPHA_TEST_PAYMENTS=1` and `ALPHAPAY_TEST_PAYMENTS=1`)
  settles payments without money; a Market order was paid through it in December 2026.
- Apps sharing Alpha's database (AlphaPay, Form) never deliver events themselves (`"events": "relay"`): Alpha's
  worker or relay delivers them, as Alpha installs every package they have. A new app sharing the database must do
  the same, and Alpha must keep installing everything it has.
- Alpha's build review window has never been checked in a browser (needs the owner's staff sign-in).
- Pushes across several server processes need Redis (`ALPHA_REDIS_URL`); none is installed locally.
- Logistics: Alpha Logistics (`../alphalogistics`, alphalogistics.localhost:5185) has screens for a company's
  deliveries, riders and zones, trips, fleet, crew and shifts, rates, timetables, freight, warehouse, customs,
  balances, claims and documents. In Alpha Market a shop's Shipping tab books freight, asks a warehouse to send
  goods out, follows customs declarations, files claims and shows balances; "Your parcels" shows a recipient
  their parcels, the code for the rider, and their claims. Answers name the other places beside their ids
  (`container.with_names`). Tried end to end in the apps (December 2026): freight booking and tracking,
  warehouse receipt and release (goods in bond held until customs clears them), customs from draft to cleared,
  claims by a shop and by a person (a person's approved claim is recorded paid with `claims.claim.pay`), a
  delivery to a person, fleet, crew and shifts, trips run by a rider, rates, cash on delivery and a payout.
  Addresses take a spot on the map (tap the map or "Use my location"); one typed without a spot is placed roughly
  by its district or region (geo), so trips are put in order and measured either way, and a trip shows its stops
  on a map. A shop says where its goods are picked up (`logistics.send_from`), which starts each trip.
  Riders share where they are from their Deliveries page (`logistics.delivery.here`, every 20 seconds while the
  page is open); the company sees its riders on a map (`logistics.rider.where`, asked every 15 seconds) and a
  recipient sees their parcel's rider. Someone sent a parcel by hand adds it to "Your parcels" with its tracking
  code and the code for the door. A rate's surcharge may be `optional` (an extra such as Fragile, pricing 0.1.1):
  it is charged only when a quote or parcel asks for it (`extras`). Still open: Alpha Logistics has no screen to
  mark a surcharge optional or to choose extras when sending; the Documents tab has not been tried.
- Alpha Tenders (`../alphatenders`, alphatenders.localhost:5186): the whole flow was run through its screens against
  the backend (December 2026): bill, tender, documents, addenda, bids, withdrawing, judging, award, contract, claims,
  certificates, changes, completion, termination, final certificates, payments recorded and voided. A certificate is also paid online
  (contracts 0.1.2): the contractor's place invoices the buyer's through billing 0.1.9, which can now bill a place, and
  is paid through its own provider. Tried with `testpay` only, never with a real provider or a card. Still open:
  splitting a tender between bidders, two-round
  shortlisting, tracking bid security, materials on site, price adjustment, interest on late payment.
- Membership alone opens a place (authority 0.1.5, `MEMBER_BASICS`): a role need not name `container.read`. To keep a
  person out, suspend or remove them.
- Commerce: refunds go back online (an order's or a return's), and invoices show what went back.
- Inventory (0.1.6): starter catalogues (`inventory.starter.list` / `.apply`), a picture per variant, and
  services with opening hours booked by the slot (`inventory.public.slots`, `inventory.booking.list`, the place's
  `inventory.time_zone`); commerce takes the slot in the cart, holds it while the order is paid for and books it
  once paid. Alpha Market books slots and sells plans from listings. Still open: no screen yet applies a starter
  catalogue, sets a variant's picture or lists the day's bookings; the market does not show variant pictures.
- Media (inventory 0.1.8, surfacing 0.1.4): an item's `media` are pictures and videos in order, each with an
  optional `match` such as `{"colour": "Red"}` tying it to every variant with those values (or the item's own
  fields); `pictures` follows its images. A listing adds the place's own `branding` media (matched the same way)
  and a shop page has `media` (its first is the banner). Alpha Market shows them, the chosen variant's first, and
  sellers edit all three. Video posters and thumbnails are not made yet.
- Pay For Me on market orders (commerce 0.1.5, billing 0.1.7): asking others to pay an order's invoice holds the
  order and its stock or slots for the shop's `commerce.pay_for_me_days` (default 3, at most 7); a request that
  closes short gives the buyer the usual minutes again; voiding the invoice (the order cancelled or expired) calls
  its requests off and everyone is refunded. Alpha Market asks from the order page and shows the link.
- Promotions (promotions 0.1.0, commerce 0.1.6, billing 0.1.8): a shop's sales (percent or amount off, on
  everything, some items or categories), codes with uses in all and per buyer, bundle prices ("3 for 9,000") and
  free delivery over an amount. It plugs into commerce through the `commerce.discounts` contract: the cart prices
  them in (a code per shop, a refused code said rather than refused), an order holds its code uses and gives them
  back when cancelled or expired, and the invoice carries the discount. `commerce.prices` gives sale prices for a
  listing; `promotions.deals` a shop's. Alpha Market shows both, takes codes in the cart, and has a Promotions tab.
  Market cards show sale prices and deals too (commerce 0.1.7 prices listed items). The cart and the Promotions
  tab were not tried signed in, only through the backend tests.
- Surfacing: PayLink requests can't be listed yet (plans can).
- The small UI items are done: Alpha Chat asks before removing someone from a group; a Pay For Me request's page
  lists shares still collecting and lets its requester call it off (paylink 0.1.9). The signed-in parts were not
  tried in a browser (adding to the cart, paying, removing someone, calling off); the backend tests cover them.
