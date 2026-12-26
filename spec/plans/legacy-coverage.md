# What is left from services.halasoftware.com

Written 2026-12-23, after framework commit d2ccbe2. It compares the old system,
`D:\halasoftware\services.halasoftware.com` (read-only), with the framework's 80 packages, and sets the order for
the rest. Line counts are the old capability's Python, without migrations, to show its size.

## Count

| | Old | Covered | Left |
| --- | --- | --- | --- |
| Platform domains (`domains/`) | 15 | 15 | 0 |
| Core capabilities (`capabilities/core/`) | 50 | 44 | 5 (and 1 not needed) |
| Sector packs (`capabilities/packs/`) | 10 | 8 | 0 (and 2 empty) |

The platform itself is done, and so is everything for payments, selling, buying work, delivery, customers and staff.
What is left is 3D worlds and publishing, the CAS bridge and the idea canvases; every sector pack is covered.

## Covered

**Platform domains, all 15:** `audit`, `registry`, `capability`, `foundations` and `settings` are in `kernel`;
`identity`, `authority`, `container` keep their names; `document` is `documents`; `engagement` is `engagement`;
`messages` and `notifications` are `notifications` with its senders; `ownership` and `provisioning` are in
`container` (owners, templates, build requests); `requests` is `approvals`.

**Core capabilities, 25:**

| Old | Framework |
| --- | --- |
| `payment` (20,061), `payment_gateway` (5,535) | `payments`, `gateway`, providers `azampay`, `selcom`, `dpo`, `flutterwave`, `vodacom`, `testpay` |
| `paylink` (5,900) | `paylink` |
| `subscription` (7,574) | `subscriptions` |
| `billing` (2,465) | `billing` |
| `finance` (5,408) | `finance` |
| `customer_credit` (2,505) | `credit` |
| `git` (13,270) | `versions`, `merging`, `proposals`, `forks`, `links`, `sharing` |
| `hr` (15,001) | `positions`, `employment`, `skills`, `leave`, `attendance`, `goals`, `appraisals`, `hiring`, `training`, `compensation`, with `roster` for shifts (payroll runs are left: see below) |
| `crm` (4,557) | `contacts`, `activities`, `cases`, `pipelines` |
| `tender` (6,879) | `tender`, `boq`, `scoring`, `approvals` |
| `paytrack` (2,728) | `contracts` (payment certificates, retention) |
| `inventory` (7,975) | `inventory` |
| `surfacing` (4,379), `catalog` (737) | `surfacing` |
| `market` (1,105), `order` (1,234), `reviews` (1,243) | `commerce` (cart, orders, returns, reviews), `pricing`, `promotions` |
| `fulfillment` (1,618), `logistics` (6,211) | `logistics`, `freight`, `customs`, `warehouse`, `tracking`, `routing`, `claims`, `settlement` |
| `geo` (873) | `geo` |
| `form` (3,791) | `form` |
| `communication` (4,641) | `thread`, `realtime` |
| `analytics` (4,176) | `analytics` |
| `settings` (934) | kernel settings |

Not needed: `legacy_halaapp` (5,070) moved the old Hala app's users; SonicPesa has its own bridge for its old API.

**Sector packs, 8 (all with code):** `retail` (its till and finance) is `pos` and `finance`; `makazi` is `rentals`; `faith` is
`giving`, `cashcount`, `remittances` and `groups`, with `events` and `fundraising`; `tourism` is `tours`; `chakula` is `recipes` and `kitchen`; `sector` (trade) is `quotes` and `lots`, with `commerce`
and `inventory` for listings and orders; `minerals` is `assays` and `trades` on `lots`; `education` (`elimumark`) is `marking`, with the school
and learning packages and `subscriptions` for its usage. `construction` and `health` were empty, so both are built new. Health is `patients`, `visits`, `prescribing`, `labs`
and `insurance`; wards and beds, theatre, maternity and immunisations come later. Construction is `sitelogs`,
`inspections`, `incidents` and `defects`, with `contracts` (variations, payment certificates, retention), `boq`,
`projects`, `tasks` and `assets` already in place.

**New in the framework, with no old capability:** `actor`, `service`, `assets`, `schedules`, `documents`,
`affiliates`, `wallet`, `storage` and its stores, `spacemail`, `nextsms`, `smtp_mail`, `firebase_push`,
`credentials`, `engagement`'s stickers.

## Left, in order

Each line is one or more framework packages, broken down so other apps can use them too, as the CRM and HR work
was. Every phase ends with the packages pushed, tested and used in an app.

### Phase 1: finish what the apps need now (built, 24 December 2026; not yet used in an app)

| Package | From | What it does | Who needs it |
| --- | --- | --- | --- |
| `payroll` (built) | `hr` | Pay runs from `compensation`: percentage, fixed and banded deductions with a Tanzania template (PAYE, NSSF, SDL, WCF), payslips, approval by another person, marked paid with a reference. Paying through `payments` is left | HR |
| `verification` (built) | `verification` (1,300) | A place or person proves who they are (KYC/KYB): documents, review by staff, expiry, a verified badge other packages check | SonicPesa (merchant KYC now lives in its bridge), Alpha Market |
| `fx` (built) | `fx` (873) | Exchange rates by date, conversion, which rate a payment used | Payments in more than one currency |
| `rewards` (built) | `rewards` (2,395) | Points a place gives for buying or doing things, kinds of points, rewards to spend them on. Never cashed out; the old game items and conversions are left | SonicPesa, Alpha Market |
| (in `engagement`, built) | `compliance` (1,344) | Stars and reviews were already in `engagement`; 0.1.7 adds named criteria, a reply from the owner and hiding with a reason | Market, tenders |
| `search` (built) | `search` (902) | One search across packages for staff and members, each package adding what it shows | Console, apps |
| (folded in, built) | `inquiries` (295) | A public contact form that opens a case: added to `cases` 0.1.1, not a package | Websites |

### Phase 2: work, events and community (built, 24 December 2026)

Split into smaller reusable packages: `content` is covered by `versions`, `dues` by `subscriptions`; check-in became `passes` (any package can issue them), tickets live in `events`, and tasks become their own package under `projects`.

| Package | From | What it does |
| --- | --- | --- |
| `tasks` (built), `projects` (built) | `projects` (10,998) | Tasks about anything (assignees, checklists, subtasks, dependencies, a board, time logged), which other packages hold through a `tasks.scope`; projects on top with a team (lead, member, viewer), milestones, risks and issues, and costs against a budget |
| `events` (built), `passes` (built) | `events` (5,191) | Events with kinds of ticket, free or paid sign-up through `payments`, a pass per seat checked at the door by `passes` (codes any package can issue), reminders and who came |
| `ballots` (built) | `community` | Votes and elections: who may vote, secret or open, results; any group can use it |
| `fundraising` (built) | `fundraising` (1,250) | Campaigns with a goal, gifts through `payments` or recorded by hand, a donor wall naming only those who agree, updates and milestones givers hear about |
| `pages` (built) | `content` (4,127) | A place's website: pages and menu links written in `versions` (history, compare, restore, no overwrites), published when ready and read by anyone, pictures from `media` |
| `templates` (built) | `template_library` (4,064) | Templates to share and make things from, for any package that plugs in a kind; numbered versions, a gallery, what was made. Websites plug in first |
| `media` (built) | `medialib` (1,670) | A place's media library on `storage`: folders, alt text, tags, and where each asset is used. Editing together is left |

### Phase 3: AI (built, 24 December 2026)

| Package | From | What it does |
| --- | --- | --- |
| `ai` (built), `claude` (built), `gemini` (built), `openai` (built) | `idea` (4,697) | AI help any package can offer (write, summarise, translate, rewrite, classify): off until a place switches it on, nothing sent until the person agrees, answers kept as drafts labelled as made with AI that change nothing until applied, limits per person and place. Providers plug in like payment providers. The old problem and idea canvases are left for later |

### Phase 4: learning and games (schools, learning and games built, 24 December 2026)

Schools came first, split into five packages any school or college uses; then learning and games, as six. 3D worlds and publishing wait for an app that needs them.

| Package | From |
| --- | --- |
| `academics`, `admissions`, `enrolment`, `registers`, `gradebook` (built) | `campus` (7,023): years and terms, programmes and their stages, subjects and curricula, classes and who teaches what; intakes and applications to an offer and admission; students, guardians, enrolment, classes and promotion; a register per day or lesson with guardians told of absences; assessments, weighted marks, grading scales, places and report cards |
| `questions`, `quizzes`, `achievements` (built) | `quiz` (6,940): a question bank of eight kinds with pools; practice, exam and survey quizzes with marking by hand and insights; XP, levels, streaks and badges |
| `courses` (built) | `learning` (1,845), `forge` (1,074): units and lessons (text, video, quiz), in order, progress and completion |
| `games`, `leagues` (built) | `gamedef` (1,441), `league` (3,188): timed games from the question bank with lives and best scores; game and match leagues with free or paid entry, tables, places and prizes |
| `worlds` | `adventure` (7,561): 3D learning worlds with missions, when an app needs them |
| `publishing` (published 3D assets and maps) | `assetforge` (686), `mapforge` (535) |
| `cas` bridge | `cas_bridge` (2,235): only if the CAS products are still sold |

### Phase 5: sector packs

Each pack becomes a small set of packages on top of the ones above, made when an app for that sector starts:
`education` / `elimumark` (10,219), `faith` (8,835: gatherings, giving, funds, groups), `sector` (6,001: lots,
quotes, orders for a trade), `minerals` (4,252: lots, assays, trades), `tourism` (2,874: tours, departures,
bookings), `makazi` (1,385: housing), `chakula` (1,038: food).

Built so far for them: `bookings` (appointments and reservations of people, rooms or things, with open slots,
deposits through payments, approval, reminders and no-shows), which tourism, health, hospitality and housing
viewings share; and `rentals` (properties, units, leases and tenants, monthly rent and deposits billed through billing),
which covers `makazi`; and `giving` (funds, gifts recorded or given online with receipts, pledges and yearly
statements), the first part of `faith`; and `cashcount` (count sheets signed off by people other than the counter before
they post, a line to a giving fund becoming a gift); and `remittances` (a place's share of its income sent up
its hierarchy, from rules set above, confirmed or disputed); and `groups` (small groups with leaders, joining,
meetings, attendance and who keeps missing). With these the faith pack is covered. `tours` (tours with an
itinerary, departures with seats, bookings with a deposit and balance through billing and a cancellation policy)
covers `tourism`. `recipes` (ingredients and costs, margins, the price for a margin, a public menu) and `kitchen`
(orders from new to served, paid, and the day's takings and margin) cover `chakula`. `quotes` (requests for a price, priced quotes, accepting billed through billing) and `lots`
(batches with a sealed history, split, combined and processed, recalled downstream, traced back) cover `sector`;
`assays` (results said honestly as declared or a lab's report, checked by someone else, kept in the
lot's history) and `trades` (a deal from agreed through ordered, confirmed and billed, dispatched out of its
lot, to delivered and settled only once paid) cover `minerals`. `marking` (paper exams marked question by
question, by hand or by a plugged-in reader, anything doubtful reviewed before marks are final, exams private to
their examiner) covers `elimumark`; its scan allowance is `subscriptions` usage. Payroll now pays out through `payments`, and `sonicpesa` makes SonicPesa one provider among others.

## Next

Phases 1 to 3 and phase 4's schools, learning and games are built; SonicPesa uses `verification`. Next: the rest of the sector packs (`bookings`, `rentals`, `giving`, `cashcount`, `remittances`, `groups`, `tours`, `recipes`, `kitchen`, `quotes`, `lots`, `assays`, `trades`, `marking`, the five health packages and the four construction packages are built), when an app for a sector starts; 3D worlds, publishing and the CAS bridge only when an app needs them.
