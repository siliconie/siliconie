# siliconie-recipes

What a dish or product is made of and what it costs: for a restaurant, a bakery, a caterer, a juice maker.

- **A recipe** has a name, a category, how many portions it makes, a price, a method, allergens and how many minutes
  it takes, and its ingredients: a quantity, a unit and a cost per unit each.
- **Costing:** what each ingredient costs, the whole recipe, one portion, and the margin at its price (in money and as
  a percent). `recipes.price_for` gives the price that keeps a margin, rounded up (`recipes.round_prices_to`, 100 by
  default).
- **The menu:** recipes marked `on_menu` (and with a price) are shown to anyone by category, without their costs.
- `kitchen` takes orders of these recipes.

Roles: **Chef** writes recipes; owners and managers too.
