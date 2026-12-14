# Types and inheritance: packages as classes

Status: step 1 (kernel) built in kernel 0.3.3; the rest is proposed. Written 2026-12-14.

## Why

The framework already has two of the three pillars of object-oriented design:

- **Interfaces.** A package declares a contract (`Contract`, `Mode.ONE` or `Mode.ALL`) and others plug in to it:
  payment providers (`payments.Provider`), storage back ends (`kernel.Transfer`), sign-in methods
  (`identity.authenticator`), thread subjects (`thread.Subject`), engagement targets (`engagement.TargetType`),
  surfacing sources (`surfacing.SourceType`), delivery (`commerce.Shipping`), template requirements
  (`container.TemplateRequirement`).
- **Encapsulation.** Four layers per package, and other packages are reached only through a package's interface.

What is missing is **inheritance**: one package defining a base type, and other packages extending it. Today every
"kind of" thing is either a hard-coded list or a private convention:

- The kernel fixes `ACTOR_KINDS = {"person", "service", "agent", "system", "anonymous"}`. A new kind of actor (a
  device, an AI agent with its own record) means changing the kernel.
- Identity keeps people in one table and "represented actors" (a place acting as itself) in another, and code branches
  on `actor.kind == "person"`.
- Container kinds (`shop`, `community`) are rows made by `ensure_kind`; the package that owns a kind cannot attach its
  own data or behaviour to it.
- Plugins are registered in code, scattered across each package's `infrastructure` and `interface` modules. Nothing in
  a manifest says "this package implements `surfacing.SourceType` for `inventory.item`", so nothing checks it at
  install.

The logistics proposal (road, sea, air, rail; vehicles, vessels, aircraft, containers; bills of lading, air waybills,
proof of delivery) needs exactly this: many kinds of one thing, owned by different packages, used through one door.

## The mapping

| OOP idea | In the framework |
| --- | --- |
| Class | A **type** a package registers with the kernel: name, parent, abstract or not, owning package, version |
| Abstract class | A **base package** that defines a type, its shared record, its life cycle, its shared operations and the **hooks** every subtype must supply. Nothing is made from the base alone. |
| `extends` | A package declares `extends: {"device": "actor"}` and keeps its own record that shares the base record's id |
| `implements` | A package declares `implements: {"inventory.item": ["surfacing.listable", "engagement.target"]}` and the kernel checks at install that the matching plugins exist |
| Polymorphism | The base's operations work on every subtype. `actor.show` returns any actor and asks the subtype's package for its own part. |
| Override and `super` | Hooks: check, on create, describe, permissions, personal data. A subtype replaces or adds to each. |
| Traits and mixins | Capabilities any type can take on: Trackable, Priced, Rateable, Locatable, Documented, Schedulable, Listable. Each is a small package that defines the trait as a contract. |
| Generics | Typed references: a field that accepts "any Actor" or "any Trackable", checked by the kernel |
| Constructor and factory | Creating through the base with a kind: the base makes its record, then hands the rest to the subtype in the same transaction |

## What changes in the architecture

### 1. A type registry in the kernel

The kernel gains a registry of types, filled from manifests at start-up:

```python
TYPES = {
    "actor": Type(abstract=True, package="actor", version=1),
    "person": Type(parent="actor", package="person", version=1),
}
```

- A type's name is unique across the platform. A dotted name starts with its package's name (`device.tracker`); a
  name with no dot (`person`) is free to any package but still unique.
- `ACTOR_KINDS` and any other fixed list of kinds go away: the valid kinds are the installed subtypes. Kinds that
  need no package (`anonymous`, `system`) stay built in.
- `siliconie_check` (and CI's `check_metadata`) fail when a declared parent is missing, when a cycle appears, or when a
  subtype does not supply every hook its base requires.

### 2. Manifests declare types, extends and implements

```python
MANIFEST = Manifest(
    name="person",
    types={"person": TypeSpec(extends="actor", summary="A human who signs in")},
    implements={"person": ["engagement.followable", "geo.locatable"]},
    ...
)
```

The registrations that live in code today (`@plugin("thread_message")`, `@plugin("surfacing_listing")`) stay as the way
to supply behaviour; the manifest becomes the promise the kernel checks them against.

### 3. Data: one table per type, sharing the id

- The base table holds what every subtype shares, plus `kind`.
- Each subtype has its own table whose primary key is the base row's id (class-table inheritance).
- Listing across subtypes reads only the base table. Subtype data is joined on demand, by the subtype's package,
  through its interface: no package queries another package's tables.
- Other packages point only at the base type (`actor_id`, `asset_id`), never at a subtype's table.
- Deleting or erasing goes through the base, which calls each subtype's hook before removing the base row.

### 4. Operations and permissions are inherited

- The base owns the shared operations (`<base>.show`, `.list`, `.search`, `.archive`, `.restore`). They work on every
  subtype and add the subtype's part through the `describe` hook.
- A subtype adds operations of its own (`person.password.change`, `vessel.voyage.plan`).
- A base permission covers every subtype unless the subtype narrows it. A subtype cannot widen a base permission.
- Licences follow the same rule: licensing the base licenses its shared operations; each subtype package is licensed
  for its own.

### 5. Events are inherited

A subtype's events are published under its own name and are also heard by listeners of the base: `person.created`
reaches a listener of `actor.created`, which receives the kind. Payloads keep the base fields at the top level so base
listeners never need to know a subtype.

### 6. Dependencies point one way

- A subtype depends on its base. A base never depends on a subtype.
- A trait depends only on the kernel. Types depend on the traits they implement, never the reverse.
- The layering checks (`LayerTests`) gain a rule for this.

### 7. Bases ship conformance tests

Each base package ships an abstract test suite (`ActorConformance`, `AssetConformance`) that every subtype package runs
in its own tests, the way every package runs `LayerTests` today. A change to a base that breaks a subtype fails that
subtype's CI, not production.

### 8. Versions

A base's type version is a contract like any other: subtypes say which versions they support, as plugins do with
`contract_version` today. Breaking a base is a breaking change for every subtype, so bases follow stricter rules: only
additive changes inside a major version.

## Rules that keep it healthy

1. **Any depth.** A type may extend a subtype, to any depth (`actor` > `device` > `device.tracker`). Hooks resolve
   up the whole line, nearest first; traits, events and permissions are inherited along it.
2. **Prefer traits to extending.** Extend only when the thing truly *is a* kind of the base: a vessel is an asset; a
   shipment is not a kind of document, it *has* documents.
3. **Keep bases small.** A base holds only what every subtype needs. When in doubt, it belongs in a subtype or a trait.
4. **No foreign keys into a subtype's table** from another package.
5. **One transaction per create, change and erase** across the base and its subtype.

## First base: actor

### Today

| Where | What |
| --- | --- |
| kernel `refs.ActorRef` | `kind` in a fixed set; `id`, `proof`, `assurance` |
| identity `Person` | People: display name, handle, avatar, contact points, sign-in, sessions, two-factor |
| identity `RepresentedActor` | A place (or other thing) acting as itself; never signs in; people act for it |
| identity service accounts | Machine accounts with API keys |
| identity `ActorSummary` | How any actor is shown: `kind`, `display_name`, `handle`, `avatar`, `active`, `represents` |

### Proposed

| Package | Type | Covers |
| --- | --- | --- |
| `actor` (base) | `actor`, abstract | Id, kind, display name, handle (unique across all actors), picture, status, contact points, who may act for it (delegation), audit, personal data export and erasure, `actor.show` / `.list` / `.search` for every kind |
| `person` | `person` extends `actor` | Profile, sessions, two-factor, recovery; today's identity people |
| `service` | `service` extends `actor` | Service accounts, API keys and their scopes |
| `agent` | `agent` extends `actor` | AI agents: owner, model, scopes, spending and rate limits, what they may do unattended |
| `device` | `device` extends `actor` | GPS trackers, sensors, point-of-sale machines: owner, pairing, keys, last seen. Tracking needs it. |
| `organisation` | `organisation` extends `actor` | A place acting as itself; today's represented actors |

Hooks every actor subtype supplies:

- `can_sign_in()`: whether this kind proves itself directly (person, service, device) or only through delegation
  (organisation).
- `describe(id)`: the subtype's part of `actor.show`.
- `on_create`, `on_archive`, `on_erase`: its own data.
- `personal_data(id)`: what it adds to an export.

Sign-in methods become implementations of an `actor.authenticator` contract, each its own package or plugin: password,
code by email or SMS, TOTP, OIDC, passkeys. Each says which actor types it serves (passwords for people; keys for
services and devices).

### Moving from today

1. Add the type registry and manifest declarations to the kernel, with `ACTOR_KINDS` still accepted as a fallback.
2. Make `actor` from identity's shared parts. **Ids do not change**: every existing person and represented actor keeps
   its id, so nothing that points at them breaks. A data migration fills the base table from both existing tables.
3. Move people into `person` and represented actors into `organisation`; identity keeps sign-in and sessions until the
   authenticator contract replaces them.
4. Replace `kind == "person"` checks with hooks, package by package.
5. Remove the fallback once every package uses the registry.

## Other bases this gives

| Base | Subtypes | Notes |
| --- | --- | --- |
| `container` | shop, community, carrier, school, clinic | Close to this already: kinds exist, but the owning package cannot attach data or hooks. `ensure_kind` becomes a type declaration. |
| `asset` | vehicle, vessel, aircraft, container box, trailer, machine | Capacity, documents with expiry, maintenance, who is using it. For logistics and any asset-heavy business. |
| `leg` | road, sea, air, rail | One part of a journey. Each mode adds its own details: vessel and voyage, flight, container numbers, border crossings. |
| `document` | invoice, bill of lading, air waybill, proof of delivery, certificate | Numbering, templates, signatures, QR checks in the base; each kind its own fields. |
| `payment method` | mobile money, card, bank account, wallet | Payments' providers already implement a contract; the methods a person keeps would extend a base. |
| `offer` | inventory item, subscription plan, event ticket, service booking | Commerce sells any offer, not only inventory items. Today commerce reads inventory directly. |

## Traits

These are the reusable packages from the logistics discussion, recast as traits any type can implement:

| Trait | A type that implements it can be... | Example implementers |
| --- | --- | --- |
| `geo.locatable` | placed on a map, searched by distance | person, shop, vehicle, listing |
| `tracking.trackable` | followed by code, through milestones and live positions | shipment, payment, repair job |
| `pricing.priced` | priced from price lists and surcharges | offer, leg, service |
| `engagement.target` | liked, rated, reported, bookmarked | listing, message, carrier |
| `surfacing.listable` | listed and searched | offer, carrier, route |
| `documents.documented` | given numbered documents | shipment, order, asset |
| `schedules.schedulable` | booked on a timetable with capacity | sailing, flight, class |

Engagement targets, thread subjects and surfacing sources already work this way in code; they become declared traits.

## Order of work

1. **Kernel**: the type registry, `TypeSpec`, `extends` and `implements` in manifests, the checks, inherited events and
   permissions, and the conformance-test helpers. Fallback for `ACTOR_KINDS`.
2. **actor**, split out of identity, with `person` and `organisation` first, then `service`. Proves the pattern on the
   most-used type, with no change to ids.
3. **Declare what exists**: container kinds as types; engagement targets, thread subjects and surfacing sources as
   `implements`.
4. **New bases built this way from the start**: `asset`, `leg`, `document`, then `offer` (moving commerce off reading
   inventory directly).
5. `agent` and `device`, when the AI and tracking work needs them.

Done: steps 1 to 3 (kernel 0.3.6, actor 0.1.2, container 0.1.8). The `ACTOR_KINDS` fallback was removed once
actor was in. `service` is its own package (service accounts, API keys and their scopes), as decided below.

## Decisions

1. **Packages.** `person` and `organisation` are subtypes inside the `actor` package (every platform needs them);
   `service`, `agent` and `device` are their own packages.
2. **Handles.** One handle namespace across every actor kind, so `@name` always means one actor.
3. **Container.** Declare the existing kinds as types now; add a subtype table only when a kind needs its own data.
4. **Depth.** No limit on depth (rule 1).
5. **"organisation" twice.** The actor type `organisation` and the container kind `organisation` (type
   `container.organisation`) share a short code on purpose: a workspace is a place, and the organisation actor is
   who acts for it (`represents_kind` `container`). Type names stay distinct; the kind code is not renamed.
6. **Who says a type implements a trait.** The type's own package, or the trait's package: in its manifest for a
   package it requires, or in an `Integration(..., implements=...)` for one it works with only when installed.
   Lookups go through `types.serving(trait, type)`, so a plug-in serves only types declared to implement its trait.

## What the kernel has (step 1)

- `siliconie.kernel.hierarchy`: `TypeSpec` and the `types` registry (`lineage`, `is_a`, `kinds`, `descendants`,
  `hooks`, `resolve`, `traits`, `implementers`, `covering`, `actor_kinds`).
- `Manifest.types`, `Manifest.implements`, `Manifest.permission_parents`, checked once every package and integration
  is loaded: parents exist and are required, no circles, parent versions match, concrete types supply their hooks,
  declared traits have plug-ins.
- `@event(..., extends=...)`: an event that is a kind of another subclasses it, and the base's listeners hear it.
- `authorize` and `visible` try a permission and then those it falls under.
- `ActorRef` accepts the kernel's own kinds and the concrete subtypes of `actor`; `ActorRef.is_a(base)`.
- `types.serving(trait, type)` and `types.served(trait)`: the plug-in in use (test overrides included) for a type
  declared to implement a trait. `types.use(package, *specs, implements=...)` declares types for a test block.
- `TypeConformance` in `siliconie.kernel.conformance` for bases to extend and subtypes to run.
- `about()` lists a package's types and traits.
