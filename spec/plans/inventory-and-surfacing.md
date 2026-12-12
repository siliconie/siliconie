# Inventory and surfacing: findings and plan

Status: proposal, nothing built. Written 2026-12-12 after reading the old code.

## What I read

| Source | Size | What it is |
| --- | --- | --- |
| services `capabilities/core/inventory` | ~8,000 lines | Items, inventories, categories, attributes, nesting, stock, price history, catalogue templates, public product discovery |
| services `capabilities/core/surfacing` | ~4,400 lines | Listings, publications, purchases, fulfilment registry, wallets, orders/reviews/shop page, Pay For Me |
| services `capabilities/core/order` | ~1,200 lines | Cart checkout over surfacing, one purchase per unit |
| services `capabilities/core/search` | ~900 lines | One generic search index fed by per-package adapters |
| services `capabilities/core/catalog` | ~700 lines | A games shelf; not related to goods |
| services `domains/foundations/commerce` | ~200 lines | Price, description and branding value objects |
| sysc-packages `commerce` | ~3,000 lines | The later rewrite: inventory and selling merged into one package, orders paid through billing invoices, fulfilment per line |
| syscadmin `inventory-catalog`, `marketplace` | screens | Catalogue tab, expiring tab, field labels, item panel; browse, buy, make listing, manage listings |

## Findings

### Inventory (what the old code got right)

1. **Item kind is an open word**, not an enum: `physical_product`, `digital_product`, `service`, anything later. Keep it, but
   give the three main kinds real behaviour (below) instead of leaving everything to `metadata`.
2. **Several inventories per place** ("Main store", "Warehouse"), each with its own items and category tree. Every place
   has a main inventory whose id is derived from the place id, so it never needs a lookup and can't be removed. SKUs are
   unique inside one inventory.
3. **Category tree** per inventory, up to 8 levels. Removing a category never removes anything: its items and children
   move up.
4. **Nesting**: an item can sit under another, either as a variant/option ("Haircut" › "Kids haircut") or as a bundle
   component with a quantity. A bundle keeps its own price and shows its components' total beside it.
5. **Prices**: base, discount %, tax, transport; the total is computed. Every change of selling price or cost is kept
   as price history. **Cost never leaves the place.**
6. **Stock** is optional per item: a level plus an append-only ledger (opening, receipt, sale, sale_void, return,
   adjustment, count, waste, transfer). Quantities are decimals (kilos, litres). Selling never blocks on the book, so
   on-hand can go negative and shows "out" until a count. Low and out are announced once per crossing.
7. **Attributes**: standard fields (SKU, barcode, unit, brand, manufacturer, batch, manufactured/expiry date, tags) and
   place-defined extra fields (text, number, date, yes/no, choice). Expiry warnings run daily.
8. **Catalogue templates**: a starter inventory (categories, items, prices, images, field labels) a place can install,
   re-install safely (refs remembered) and export. Clashes (same SKU/name) are decided per item.
9. **Public product discovery**: a place opts an inventory in; only active items with selling prices show. The same
   real product across shops is matched by barcode, or by name + brand + unit, so a buyer sees "who sells this and
   for how much" without a shared product table.

### Inventory (what was weak)

- Physical, digital and service items were the same record; digital delivery (a file, a link, a licence key) and
  services (duration, bookings) lived in loose metadata and only partly in the later rewrite.
- **No variants with their own stock and price** in a clean way: nesting was used for it, which mixes "options" with
  "bundles".
- Expiry was per item, not per batch/lot; the code itself says so.
- Several sidecar tables existed only because the old item service rebuilt the entity field by field.
- No reservations: stock was only taken on completed sale, so two buyers could buy the last one.

### Surfacing (what the old code got right)

1. **A listing points at anything** by an opaque reference (`source package`, `source type`, `source id`): an
   inventory item, a subscription plan, a template, a course, a ticket. Surfacing never imports what it sells; the
   owning package registers how to describe it (seed) and how to deliver it (fulfilment handler).
2. **Snapshot, not live**: the listing keeps its own title, price and pictures; a purchase keeps the price paid.
3. **Publications**: one listing published into several *spaces* (the marketplace, a place's storefront, a catalogue)
   with a *scope* (this place only, my places, the whole platform).
4. **Pricing modes**: free, one-time, subscription.
5. **Purchase states** separate "money moved" from "delivered": `fulfillment_failed` is a real, followed-up state.
6. **Idempotency keys** on purchase and checkout.
7. **Orders**: placed › preparing › shipped › delivered by the seller, received by the buyer. Reviews only from buyers,
   one reply from the seller. A public shop page with rating and listings.
8. **Engagement on listings** (likes, saves, comments, reports) with milestone notifications, and Pay For Me for a
   listing.

### Surfacing (what was weak)

- Purchases were **one record per unit** (a quantity of 3 meant three payments). The later rewrite fixed it with one
  order per shop with lines.
- Payment went through marketplace-owned wallets and transfers; we now have `payments.collect`, PayLink and billing.
- Search was a separate package that reindexed fully and never synced in real time; discovery was a second, separate
  search inside inventory. Two half-solutions to the same problem.
- No ranking beyond "newest" or "cheapest", no featured/promoted slots, no recommendations, no feeds.
- No stock reservation at checkout, no shipping/delivery options, no returns.

## Proposal: split into four packages

A complete marketplace needs more than two packages, but each should stay small and do one job. **Round 1 is
`inventory` and `surfacing`**, as you asked; `commerce` (cart, orders, fulfilment) and later `logistics` build on them.

```
inventory   what a place has:   items, variants, stock, prices, digital assets, services
surfacing   who can find it:    listings, spaces, search, ranking, feeds, storefronts
commerce    buying it:          cart, checkout, orders, fulfilment, reviews, returns   (round 2)
logistics   moving it:          delivery options, shipments, tracking                   (later)
```

Surfacing lists anything, not just inventory: subscription plans, Pay For Me requests, forms, threads/groups later.
That keeps it the platform's discovery layer, not just a shop window.

## Plan: `inventory` (round 1)

**Places and licence.** Licence key `inventory`. Roles: inventory manager (catalogue), stock keeper (movements only),
cost viewer (buying prices). Members see the catalogue without costs.

**Model**

- **Inventory**: name, position, location (optional), main one derived from the place id, at most 20 per place.
- **Category**: tree per inventory, 8 levels, removing moves contents up.
- **Item**: title, description, kind (open word, with `physical`, `digital`, `service` built in), status
  (draft › active › archived), category, pictures (storage purpose `inventory.picture`), tags, standard attributes,
  extra fields, cost (minor units, never shown outside).
- **Variant**: every item has at least one (the default). A variant has its own options (`{"size": "M", "colour":
  "red"}`), SKU, barcode, price and stock. Options are declared on the item (`size: S, M, L`). This replaces using
  nesting for options.
- **Bundle**: an item made of variants with quantities; its own price, components' total shown beside it; selling a
  bundle moves its components' stock.
- **Price**: base, discount %, tax %, transport; total computed. Price history for selling price and cost.
  Currency per item, defaulting to the place's.
- **Kind-specific parts**
  - physical: weight, dimensions (for logistics later), stock tracked.
  - digital: one or more **deliverables**: a file in storage (`inventory.deliverable`, private), an access link, or a
    pool of licence keys handed out one per sale. Download limits and link expiry.
  - service: duration, capacity per slot, where (on site, at the customer, online). Booking itself comes later; the
    item says what is bookable.
- **Stock**: optional per variant. Level, reorder level, append-only ledger (opening, receipt, sale, sale_void, return,
  adjustment, count, waste, transfer between inventories). **Reservations** with an expiry, so checkout can hold the
  last one while the buyer pays; released on expiry or cancel, turned into a sale on payment. Selling past zero stays
  allowed by default; a place can switch to "refuse when out".
- **Batches** (optional per item): lot number, expiry, quantity; stock moves first-expiring-first-out. Daily expiry
  warnings.
- **Extra fields** per place: text, number, date, yes/no, choice, with labels in the place's language.

**Operations** (member/manage/public, like the other packages)

- Inventories, categories, fields: list, make, rename, move, remove.
- Items: make, change, publish, archive, duplicate, pictures, variants, bundle components, deliverables, licence keys.
- Stock: receive, adjust, write off, count, transfer, ledger, low/out list, expiring list, valuation (cost × on hand).
- Import/export: CSV of items and stock; catalogue templates (install, re-install, export) through container
  templates' requirement plugin so a template like "Pharmacy" can bring a starter catalogue.

**Calls for other packages** (`inventory.api`)

- `describe(item or variant)`: title, picture, price, kind, availability; for surfacing's listing seed.
- `reserve(variant, quantity, reference, minutes)`, `release(reference)`, `commit(reference)`: for commerce checkout.
- `deliver(variant, person, reference)`: hands out a digital deliverable (file link, access link, licence key) once
  per sale; for commerce fulfilment.
- `available(variants)`: in stock or not, for surfacing badges.

**Events**: item published/archived/changed, price changed, stock moved, stock low, stock out, expiring (daily).

**Notifications**: low/out stock and expiring batches to stock keepers.

**Personal data**: none about customers; the actor on ledger entries is exported/anonymised.

## Plan: `surfacing` (round 1)

**Places and licence.** Licence key `surfacing` for places that list. Browsing needs no licence. Roles: listing
manager per place; platform "curator" for featured slots and moderation.

**Model**

- **Source type** (a plugin, like engagement's target types): a package registers what it can list
  (`inventory.item`, `subscriptions.plan`, `paylink.request`, `form.form`...) and answers: describe (title, picture,
  price, place), visible to whom, available or not, and the link to open it. Surfacing never imports them.
- **Listing**: source reference, a snapshot of title/summary/pictures/price kept fresh by the source's change events
  (so search stays right), status (draft › active › archived), a **search document** (words, tags, category path,
  attributes for filters), place, location (for "near me").
- **Space**: where listings appear. Built in: `marketplace` (platform-wide), `storefront` (one place's shop page),
  `community` (a community's members). Packages can add spaces.
- **Publication**: listing × space × scope (this place, my places, platform). One listing in several spaces.
- **Collections**: hand-made groups of listings ("Back to school", a seller's "Featured"), per place or by curators.
- **Promotion**: featured slots in a space, with start/end, set by curators; paid promotion later through payments.

**Finding things**

- **Search**: one index for all listings, PostgreSQL full-text (`websearch_to_tsquery`) with trigram fallback for
  typos and Swahili/English stemming where possible; filters on kind, category, price range, place, location radius,
  attributes, in stock. Synced on source events, not by full reindex, with a rebuild command for repairs. It replaces
  both the old search package and inventory's discovery.
- **Same product, many sellers**: results group items that share a barcode, or the same name + brand + unit, showing
  cheapest and how many places sell it (from the old discovery).
- **Ranking**: a score per listing from text match, freshness, engagement (likes, saves, ratings from the engagement
  package), sales count (from commerce later), availability, and promotion. Weights are settings, so they can be tuned
  without code.
- **Feeds**: "new in places you follow", "popular this week", "near you", "because you saved…" (simple: same category
  and tags). Computed on read with caching; no machine learning in round 1.
- **Storefront**: a place's public page: name, picture, rating, collections, listings, search inside it.

**Engagement**: listings are an engagement target (`surfacing.listing`): reactions, saves (bookmarks), follows of a
place, reports, ratings. Ratings shown on listings come from commerce reviews later; engagement ratings until then.

**Operations**: listings (make from a source, change, publish to spaces, withdraw, archive), collections, featured
slots; public: search, listing, storefront, feeds, suggestions as you type.

**Calls for other packages**: `surfacing.api.refresh(source_type, source_id)` when something changes, `forget` when
it's deleted; `listing_of(source)`.

**Events**: listing published/withdrawn/changed; a viewed/opened counter kept aggregated for ranking (no per-person
tracking stored beyond what feeds need, and that is exportable/erasable).

**Not in surfacing**: buying. A listing's "Buy" goes to commerce (round 2) for inventory items, to subscriptions for
plans, to PayLink for requests: the source type says where.

## Order of work

1. `inventory` domain and tests: inventories, categories, items, variants, prices, stock ledger, reservations.
2. `inventory` digital deliverables, services, batches, extra fields, import/export, templates.
3. `surfacing` domain and tests: source types, listings, spaces, publications, search index and sync.
4. `surfacing` ranking, grouping, feeds, collections, featured slots, engagement target.
5. Register sources: inventory items, subscription plans, PayLink requests.
6. Install in Alpha; screens in a client app (a new "Alpha Market" app, or inside AlphaPay: your call).
7. Round 2: `commerce` (cart, one order per place with lines, payment via payments/PayLink/billing, fulfilment per
   line using `inventory.deliver`, reviews, returns and refunds).

## Questions for you

1. **Four packages** (inventory, surfacing, then commerce and logistics) instead of the old single commerce package?
   I recommend yes.
2. **Variants as their own records** with price and stock, replacing nesting for options? I recommend yes.
3. **Reservations at checkout** (hold stock while paying)? I recommend yes; it stops overselling the last item.
4. **One search in surfacing** replacing the old search package and inventory discovery? I recommend yes.
5. **Which client app** shows the marketplace: a new one (Alpha Market) or AlphaPay?
