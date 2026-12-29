# Bills of quantities (boq)

Priced lists of work or goods. The first of four small packages (boq, approvals, scoring, credentials) that tenders
and contract certificates (the old PayTrack) will be built on; also for quotations, estimates and purchase orders.

## What the old code did, and what changes

- A construction tender's bill was a spreadsheet file, and a certificate read its value from one cell. Nobody could
  trace an amount back to measured work. Here the lines are records; spreadsheets are for import and export only.
- A sourcing offer for 1 line of 10 had the lowest total and won on price. Here an offer says whether it is
  `complete`, an incomplete one is refused unless the caller allows it, and only complete offers can be the lowest.
- Bidders were shown the buyer's target price. Here a version is shown `blank` to them: no rates, except the
  provisional sums they must carry.
- A negotiated price replaced the offered one. Here a revision is a new offer that names the one it revises.

## What it keeps

- **Bill**: a title, a reference, a currency, and what it is about. Its lines change freely.
- **Line**: a section (up to 4 deep) or an item with a unit, a quantity, a rate and specs. Numbers (1.2.3) follow the
  order. A `provisional` item is a sum the owner sets and every offer carries unchanged.
  Since 0.1.1 it may also have its own `code`, an `origin` (its id in the estimate it came from) and `workings` (how the
  quantity came about), and a quantity of 0 makes it "rate only".
- **Version**: the lines frozen at one moment. Offers and measurements stand on a version, never on the bill, so a
  change never reaches what people already relied on. Line ids stay the same from version to version.
- **Offer**: someone's rates against a version, for another package's record (a bid, a quotation).
- **Measurement**: how much of each line is done to date (cumulative), valued by the offer's rates or the bill's.

## Rules

- An offered quantity is at most what was asked; less makes the offer incomplete.
- A rate-only item must be priced though it adds nothing to the total, and its rate cannot go up in a revision, where
  the lower total would hide it. Doing any of it is measured beyond the bill.
- People pricing a bill, and the contractor later, see the workings only if the bill says so; never the origin while
  pricing.
- A measurement beyond the bill is refused unless the person says so, and the lines over are named.
- A line added after the offer was made is valued at the bill's rate. A line the offer left out has no rate, and
  cannot be measured: the owner's estimate is never taken for a contract price.
- Finished measurements do not change. A correction is the next measurement, which may be lower.

## Who sees offers

boq has no operations for offers: the package that owns the bid decides who may see it and when (sealed until the
deadline, for a tender). It uses `siliconie.boq.interface.api`.

## Later

- Reading and writing spreadsheet files; `boq.bill.load` takes rows already.
- Building a rate from labour, material and plant (estimating).
