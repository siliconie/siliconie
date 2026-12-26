# siliconie-commerce

Selling what places offer, on Siliconie.

- **Offers:** anything whose type implements the `commerce.offer` trait, plugged in as an `Offer`: inventory
  variants (built in) and subscription plans (where subscriptions is installed: paying the order subscribes the
  buyer, one plan at a time, not returnable). A package adds its own by declaring its type implements
  `commerce.offer` and plugging in an `Offer` for it.
- **Cart:** offers from any places (`commerce.cart.add` with `variant`, or `offer_type` and `offer`), priced
  fresh each time it is shown.
- **Checkout:** one order per place, all or none, at today's prices. Stock is held while the buyer pays the order's
  billing invoice; a free order is paid at once. An order nobody pays in time is cancelled and its stock let go.
- **Fulfilment, line by line:** digital goods are handed over when paid; services are booked and done; goods are
  collected with the buyer's pickup code, or delivered through a `commerce.shipping` plug-in (such as logistics).
- **Cancelling:** the buyer before paying; the place before anything was handed over (what was paid is owed back).
- **Returns, refunds and reviews:** returns within the place's days, put back on the shelf; refunds the place
  records once it gave the money back, or sends online (`commerce.refund.send`, or `commerce.return.refund` with
  `online`) through the payments that paid the order, which count once the provider confirms them; one review per
  thing received, with one reply from the place.
- **Talking about an order:** where `thread` is installed, an order (type `commerce.order`) is a thread's
  subject. The buyer and the place's staff talk there (`thread.subject.open`). Once the conversation has started,
  each step is posted in it as a note: paid, each line's progress, done, cancelled, a return asked for and
  answered, a refund. The place's answer to a return starts the conversation if need be.

Other packages use `siliconie.commerce.interface.api`.
