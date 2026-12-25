# siliconie-lots

Batches of anything someone can point at: a harvest of coffee, a pallet of cement, a tank of milk, a bag of ore.

- **A lot** has a code (10 letters and digits, such as `K7M2Q9XT4R`), a product, a quantity and unit, where it came
  from (a farm, a mine, a supplier, with a region and a map point), and any attributes (grade, moisture).
- **Its history:** made, moved, stored, tested, graded, packed, sold, used, or a note, with any details. Each entry
  is sealed with the one before it, so an entry changed, removed or put out of order afterwards shows
  (`lots.lot.check`). Selling or using takes quantity out of the lot; at nothing it's used up.
- **Splitting** a lot into smaller ones, **merging** lots of the same thing, and **processing** lots into something
  new (cherry into green coffee, ore into concentrate) link every new lot to what went into it.
- **Recalling** a lot recalls every lot made from it, wherever the links lead, and tells other packages
  (`lots.recalled`).
- **Tracing:** a lot marked public can be traced by anyone with its code, back through every public lot that went into
  it, with whether each history holds together.
- Other packages add to a lot's history through `lots.interface.api` (an assay's results, a sale).

Roles: **Keeps lots** makes lots and records what happens; owners and managers also recall.
