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

Old code, **read-only reference**, never change it: `D:\halasoftware\services.halasoftware.com`,
`D:\halasoftware\sysc-packages`, `D:\halasoftware\syscadmin.halasoftware.com`.

Plans live in `framework/spec/plans/`:

- `types-and-inheritance.md`: packages as classes. **The current work.** Read it before step 3 below.
- `inventory-and-surfacing.md`: findings from the old code and the design of inventory, surfacing, commerce,
  logistics (all built).

### Framework packages

| Group | Packages |
| --- | --- |
| Core | `kernel` (0.3.4), `actor` (0.1.0), `identity`, `container`, `authority`, `http`, `realtime` |
| Files and messages | `storage` (+ `local_disk`, `s3_store`), `notifications` (+ `firebase_push`, `smtp_mail`) |
| Money | `payments` (+ providers `azampay`, `selcom`, `vodacom`, `flutterwave`, `gateway`), `finance`, `paylink`, `subscriptions`, `billing` |
| People and content | `form`, `engagement`, `thread` |
| Market | `inventory`, `surfacing`, `commerce`, `logistics` |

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
"$PY" $W "$PY" tools/run_tests.py kernel        # one package; no argument = all 30 (~4 min)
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
| `actor` base package (step 1 of section 5) | Done; nothing installs it yet but its own tests and `all_settings` |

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
- `ActorRef` accepts `system`, `anonymous` and the concrete subtypes of `actor`. While no package declares
  `actor`, it accepts the old `person`, `service`, `agent`.
- `siliconie.kernel.conformance.TypeConformance`: bases extend it; subtype packages run it.
- Example of all of it: `packages/kernel/tests/sample/manifest.py` and `packages/kernel/tests/test_hierarchy.py`.

## 5. Next: the actor base (step 2 of the plan)

The owner chose: `person` and `organisation` are subtypes **inside** a new `actor` package; `service`, `agent`
and `device` become their own packages later; one handle namespace across every kind; ids never change.

Where things are today, in `packages/identity/src/siliconie/identity/`:

- `domain/entities.py`: `Person` (status, display name, locale, time zone, avatar) and `RepresentedActor`
  (`kind`, `represents`: a place acting as itself; never signs in).
- `infrastructure/models.py`: tables `identity_person`, `identity_represented_actor`, `identity_handle`
  (`owner_kind`, `owner_id`, one namespace already), `identity_identifier` (emails and phones, FK to person).
- `interface/api.py`: `ActorSummary(id, kind, display_name, handle, avatar, active, represents)`, `actors(ids)`,
  `actor(id)`, `holder_of(handle)`, `represent(kind, represents, name)`, `represented(...)`. Other packages call
  these; keep their shape.
- About 86 lines across 17 packages use `"person"` directly (`grep -rn '"person"' packages/*/src`); the
  most are in identity, container, subscriptions, payments, authority.

Suggested steps, each one committed with all tests passing:

1. **Done.** New package `packages/actor` (0.1.0, kernel 0.3.4 so `actor` may be in the core tier). What
   differs from the sketch below: events must start with the package's name, so the kind events are
   `actor.person.created` and `actor.organisation.created` (both extend `actor.created`); `service` is declared
   in `actor` for now, because once `actor` is declared the legacy kinds stop being accepted and identity's
   service accounts act as `service`; `agent` is not declared (nothing makes agent actors). The handle table is
   `actor_handle` (actor id, no owner kind), new and empty: identity still uses `identity_handle` until step 3.
   Hooks: `can_sign_in`, `on_create`, `created` (the event to emit), `describe`, `on_archive`, `on_erase`,
   `personal_data`. An organisation keeps `represents_kind` and `represents` in `actor_organisation`; its
   `ActorSummary.kind` is `organisation`, where identity's said `container`, so step 3 maps it.
   Operations: `actor.show`, `actor.search` (members), `actor.list`, `actor.archive`, `actor.restore` (platform).
   The original sketch:
   **New package `packages/actor`**, requires `kernel >=0.3.3`. Declares:
   - `TypeSpec("actor", abstract=True, hooks="actor.kind")`, `TypeSpec("person", extends="actor")`,
     `TypeSpec("organisation", extends="actor")`;
   - contract `actor.kind` (Mode.ALL, `type: ClassVar[str]`) with hooks `can_sign_in()`, `describe(ids)`,
     `on_archive(id)`, `on_erase(id)`;
   - base table `actor_actor(id, kind, display_name, avatar_file_id, status, created_at)` and the handle table
     (moved from identity, same rows);
   - events `actor.created`, `actor.changed`, `actor.archived`; `person.created extends actor.created`;
   - interface `actor.show`, `actor.list`, `actor.search`, plus the Python API identity has today.
   - an `ActorConformance(TypeConformance)` suite, run for person and organisation.
2. **Data migration**: fill `actor_actor` from `identity_person` (kind `person`) and
   `identity_represented_actor` (kind `organisation`), keeping ids. Decide with the owner whether
   represented actors of other kinds than `container` exist (check the database) before mapping them all.
3. **Identity depends on actor**: people's own fields stay in identity's table, keyed by the same id;
   `identity.interface.api` keeps working by delegating to actor. Sign-in, sessions and two-factor stay in
   identity until the `actor.authenticator` contract replaces them (plan, "Proposed").
4. **Replace `"person"` checks** package by package with `types.is_a(kind, "person")` or a hook, bumping
   each package's version.
5. **Remove the fallback** in `kernel.hierarchy` (`LEGACY_ACTORS`) once nothing creates `service` or `agent`
   actors without a package; until then `service` and `agent` must either get their packages or stay legacy.
   Note: once `actor` is declared, the legacy kinds stop being accepted, so `service` / `agent` actors in the
   database or tests will fail `ActorRef`. Check `grep -rn '"service"\|"agent"' packages/*/src packages/*/tests`
   before step 1 lands, and either declare them as types in `actor` for now or keep them in the fallback.
6. Run Alpha's and Form's backend tests and migrations after each step; both install identity.

## 6. After actor

In the plan's order (details in `types-and-inheritance.md`, "Other bases", "Traits", "Order of work"):

1. Declare container kinds (`shop`, `community`, `organisation` template kinds) as types under `container`;
   `ensure_kind` becomes a type declaration. Subtype tables only when a kind needs data.
2. `service`, `agent`, `device` packages.
3. The reusable logistics bases and traits, designed earlier in this conversation:
   - packages: `geo` (addresses, regions, distance), `assets` (vehicles, vessels, aircraft, machines), `roster`
     (crews, shifts), `schedules` (timetables with capacity), `routing` (trips with several stops),
     `tracking` (milestones, live positions), `pricing` (rate cards, surcharges), `documents` (numbered
     documents, proof of delivery), `claims`, `settlement` (payouts, cash on delivery);
   - logistics-only: `freight` (sea and air bookings), `warehouse`, `customs`;
   - modes (road, sea, air, rail) are subtypes of a `leg` base, not packages.
   Suggested order: geo and tracking; assets, roster, pricing; routing and documents; settlement and claims;
   schedules and freight; warehouse and customs.
4. Make commerce sell any `offer` (inventory item, plan, ticket, booking), not only inventory items.

## 7. Known gaps

- No real payment has run locally: a provider's sandbox keys (e.g. AzamPay) are needed for a test business.
- Alpha's build review window has never been checked in a browser (needs the owner's staff sign-in).
- Pushes across several server processes need Redis (`ALPHA_REDIS_URL`); none is installed locally.
- Logistics: no trips with several stops, no delivery photo upload, no live rider location, no carrier payouts
  or cash on delivery.
- Commerce: online refunds aren't built.
- Inventory: no catalogue templates, no picture per variant, no booking slots for services.
- Surfacing: subscription plans and PayLink requests can't be listed yet.
- Small UI items: removing someone from a group has no confirmation; a Pay For Me request's page doesn't show
  shares still collecting and has no "call off" button for the requester.
- AlphaPay's place helper still has a misnamed constant `PLATALPHAPAY_KIND` (harmless).
