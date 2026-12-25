# siliconie-kitchen

The kitchen of a restaurant, a cafe or a takeaway, on top of `recipes`.

- **Taking an order:** dishes from the place's recipes with a quantity and a note each (no onions), for dining in
  (with the table), takeaway or delivery. Each line keeps the dish's price and what a portion cost as they were
  when ordered. A till's own `reference` sent again answers the first order, so a retry never orders twice.
- **The board:** every open order, oldest first, by status: new, preparing, ready. Cooks move orders on (never back);
  whoever took the order is told when it's ready. An order is served, or cancelled until then unless it's paid.
- **Paying** records how: cash, mobile money, card or other.
- **The day:** orders, open, served and cancelled; takings, what the food cost and the margin; by channel and by way
  of paying; the busiest dishes; and how many minutes orders take to be ready.

Roles: **Waiter** takes orders and records payment; **Cook** moves orders through the kitchen; owners and managers
also see the day's figures.
