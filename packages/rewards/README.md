# siliconie-rewards

Loyalty points a place gives its customers or members, and rewards to spend them on.

- **Points** are a place's own kind (stars, coins, points), with a most anyone may hold and whether people may send
  them to each other. They are never money and cannot be cashed out.
- **Every change** is kept: awarded, taken back, spent, sent, received or refunded, with who did it and why. A
  balance can never go below nothing.
- **Other packages award points** with `api.award(place, person, "points", 50, "order 1042", key="order:1042")`;
  the key makes it happen once however often it is called.
- **Rewards** cost points, can have stock, a most per person, and dates. Spending makes a redemption that staff mark
  given; cancelling one gives the points back.
