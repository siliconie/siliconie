# siliconie-inventory

What a place offers (physical goods, digital goods and services), with their variants, prices and stock, and the
digital things handed to buyers.

## What it does

- **Inventories.** A place keeps one or more stock lists ("Main store", "Warehouse"). The main one's id comes from
  the place's, so it never needs looking up, and it cannot be removed. Another inventory may be removed only once it
  holds no items.
- **Categories** form a tree in each inventory, at most 8 levels deep. Removing one never removes anything: its
  sub-categories and items move up.
- **Fields.** A place names its own extra fields (text, number, date, yes/no, choice); items' values are checked
  against them.
- **Items.** Each has a kind: `physical` (weight and size), `digital` (deliverables), `service` (duration, capacity,
  where) or any other word. Items are drafts until published, and archived rather than removed once they have
  history. Pictures are uploaded for `inventory.picture`.
- **Variants.** Every item has at least one. An item's options (`size: S, M, L`) give each variant its own SKU
  (unique in its inventory), barcode, price and stock; changing the options carries the variants along, and two
  variants never share options.
- **Bundles** are made of other items' variants with quantities; they keep their own price, show their parts'
  total, and selling one moves its parts' stock.
- **Prices.** A base price, a discount percent, a tax rate and transport; the total is worked out. Every change of
  price or cost is kept. Costs are seen only with `inventory.costs`.
- **Stock**, for tracked items: an append-only ledger (opening, receipt, sale, sale_void, return, adjustment,
  count, waste, transfer) in decimals. Selling may go below zero unless the place sets `inventory.refuse_when_out`.
  Low and out are told to the stock keepers once each time they are crossed.
- **Batches**, for items that keep them: lot numbers and expiry dates; stock leaves first-expiring-first-out, and
  stock keepers are warned `inventory.expiry_warn_days` (30) before a batch expires.
- **Reservations** hold stock for a reference (such as an order) while a buyer pays; they are released when they
  run out or are called off, and committed as a sale.
- **Digital goods.** A deliverable is a private file (`inventory.deliverable`, with a download limit), an access
  link, or a pool of licence keys. Delivering a sale hands the buyer one grant per deliverable, once per reference;
  a refund revokes them. Buyers find theirs at the platform's root.
- **Importing and exporting** rows, such as a spreadsheet's, with categories as paths ("Food / Grains").
- **Personal data:** a person's digital goods are exported and erased; their name comes off stock records.

## For other packages

```python
from siliconie.inventory.interface import api as inventory

inventory.describe(item_id)                       # title, prices, pictures, availability; never costs
inventory.reserve(there, [{"variant": v, "quantity": "2"}], "order:1", minutes=15)
inventory.commit(there, "order:1")                # or release(); void() puts a sale back
inventory.deliver(there, v, buyer, "order:1:1")   # digital goods; revoke() after a refund
```

Events: `inventory.item.published`, `.archived`, `.changed`, `inventory.price.changed`, `inventory.stock.moved`,
`.low`, `.out`, `inventory.batch.expiring`, `inventory.delivered`.

## Operations

| Audience | Operations |
| --- | --- |
| `manage` | `inventory.inventory.*`, `inventory.category.*`, `inventory.field.*`, `inventory.item.list`, `.show`, `.create`, `.update`, `.publish`, `.archive`, `.duplicate`, `.remove`, `.import`, `.export`; `inventory.variant.create`, `.update`, `.remove`; `inventory.price.history`; `inventory.picture.upload`, `inventory.deliverable.upload`, `inventory.upload.finish`; `inventory.deliverable.create`, `.remove`; `inventory.keys.add`; `inventory.stock.move`, `.count`, `.transfer`, `.ledger`, `.batches`, `.expiring`, `.value` |
| `member` | `inventory.grant.mine`, `inventory.grant.open` |
| anyone | `inventory.public.item` |

Roles: owner, manager, stock keeper (moves stock, never sees costs or changes the catalogue).
