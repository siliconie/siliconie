# siliconie-surfacing

How people find things: listings of what other packages own, shown in spaces, found with one search, ranked, and
offered in feeds, collections and featured slots. Buying is not here: a listing's `action` says which package sells it.

## What it does

- **Source types.** A package plugs in what can be listed (`SourceType`): it gives a snapshot (title, pictures,
  price, category path, tags, brand, unit, barcode, attributes, availability, whether it may be shown now, its link
  and how it is bought) and says who may list it. Surfacing never reads another package's records. Inventory items
  (`inventory.item`) are built in where inventory is installed.
- **Listings** keep that snapshot, kept fresh by the source's events or `surfacing.api.refresh`. A thing that may
  no longer be shown (such as an archived item) is hidden until it may be again; a deleted thing takes its listing
  with it. A place lists things by hand, or on its own as soon as they are published (`surfacing.auto_list`, on by
  default; `surfacing.auto_marketplace` adds the marketplace).
- **Spaces** (`Space`, so packages can add more): the `marketplace`, each place's `storefront`, and a `community`
  (scoped by its id; only its members look in or show listings there). A listing shown nowhere is a draft.
- **Search**: PostgreSQL full text over every live listing in a space, each word also matching as the start of a
  longer one, with trigram similarity for typos where `pg_trgm` can be installed. Filters: kinds, category (with
  what is under it), places, currency, price range, available now, attributes, and a radius around a point.
- **Ranking**: match, freshness, engagement (likes, saves, shares, ratings), views, availability and featured slots,
  each weighed by a platform setting (`surfacing.weight_*`, `surfacing.fresh_days`), so it is tuned without code.
- **The same product from several places** (same barcode, or same name, brand and unit) can come back as one
  result with how many places sell it and the lowest price; a listing shows where else it is sold.
- **Feeds**: new, popular, near (the shop's place on the map), following (shops the person follows), for you (like
  what they saved), similar (to a listing). Suggestions as people type.
- **Shop pages**: name, about, picture, city and place on the map; collections; listings, searchable.
- **Collections** put together by hand, a place's or the platform's; **featured slots** in a space, for a while.
- **Curators** (a platform role) feature listings, make the platform's collections, and take listings down saying
  why; the place sees the reason.
- **Engagement**: a listing (`surfacing.listing`) is liked, saved, shared, rated and reported; a shop page
  (`surfacing.storefront`) is followed, rated and reported.
- **Licence**: listing needs the place's `surfacing` licence; looking needs none.

## For other packages

```python
from siliconie.surfacing.interface import api as surfacing

surfacing.refresh("inventory.item", item_id)      # it changed
surfacing.forget("inventory.item", item_id)       # it was deleted
surfacing.listing_of("inventory.item", item_id)   # its listing, or None
```

Events: `surfacing.listing.published`, `.withdrawn`, `.changed`, `.taken_down`.

`python manage.py siliconie_surfacing_rebuild` reads every listed thing again, to repair the search.

## Operations

| Audience | Operations |
| --- | --- |
| `manage` | `surfacing.listing.list`, `.show`, `.create`, `.publish`, `.withdraw`, `.refresh`, `.remove`; `surfacing.storefront.show`, `.update`; `surfacing.picture.upload`, `surfacing.upload.finish`; `surfacing.collection.list`, `.create`, `.update`, `.remove` |
| `platform` | `surfacing.listing.all`, `.take_down`, `.restore`; `surfacing.promotion.list`, `.create`, `.update`, `.remove`; `surfacing.curated.list`, `.create`, `.update`, `.remove` |
| anyone | `surfacing.search`, `surfacing.suggest`, `surfacing.feed`, `surfacing.featured`, `surfacing.listing.open`, `surfacing.storefront.open`, `surfacing.collection.open` |
