# siliconie-promotions

What places take off their prices:

- **sales** on everything, some items or some categories (and those under them), as a percentage or an amount off
  each unit, for a time;
- **discount codes** buyers give at checkout, off everything or what they cover, once what they cover reaches a
  minimum;
- **bundle prices**, such as 3 for 10,000, the dearest units bundled first;
- **free delivery** over an amount, by itself or with a code.

Each can be limited to a number of uses in all and for each person. A use is held by what used it (an order) and
given back when it is called off.

Where commerce is installed, its carts and checkouts are priced with them; other packages that sell call
`siliconie.promotions.interface.api` (`price`, `redeem`, `release`).
