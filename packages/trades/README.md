# siliconie-trades

One deal for a quantity of goods, followed stage by stage: for minerals, coffee, cashews, cement, timber.

- **Agreed:** the seller writes down the deal agreed with a buyer: what, how much, at what price and currency,
  a deposit percent, the Incoterm, where and by when it's delivered, the terms, and the lot it comes from (`lots`).
  The buyer is told. Trades are numbered T-2026-0001 per place.
- **Ordered:** the buyer orders it, with their purchase order number if they have one.
- **Confirmed:** the seller confirms; the deposit is billed now and the rest by the delivery date through billing.
- **Preparing, inspected:** the seller records getting it ready and any sampling, weighing or inspection.
- **Dispatched:** handed to the carrier, with the shipment's details; the quantity leaves its lot as "sold".
- **Delivered:** the buyer says what arrived, with anything short or wrong. **Settled** comes only once it's
  delivered and billing says every invoice is paid; then the seller **closes** it.
- **Disputes:** after dispatch the buyer can dispute; the seller says how it was settled before closing.
- **Cancelling:** the buyer before the seller confirms, the seller before dispatch; unpaid invoices are called off
  and what was paid is sent back where the provider can, else noted to give back by hand.
- Every step is kept on the trade's timeline, and the buyer and whoever set it up are told.
- **From a quote** (`trades.trade.from_quote`): where `quotes` is installed, an accepted quote becomes a trade,
  already confirmed, with the quote's buyer, price and terms and its own invoices, so nothing is billed twice. A
  quote becomes one trade at most; cancelling such a trade leaves its money to the quote.
- **Recalls:** when `lots` recalls a lot, every trade for goods from it, or from a lot made from it, notes the
  recall on its timeline, and its buyer and whoever set it up are told. Nothing else changes.

Roles: **Runs trades**, with owners and managers; everyone signed in can buy.
