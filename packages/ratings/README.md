# siliconie-ratings

Stars and reviews for anything another package says can be rated: a shop's items, a business, a course.

- **A package plugs in** a `ratings.subject` for one of its types: it says what the thing is called, and whether a
  person may rate it (for example, only people who bought it).
- **People rate** from 1 to 5, with up to ten named criteria and some words, once per thing; rating again changes it.
- **The place** replies to a rating, and can hide an unfair one with a reason. Hidden ratings do not count.
- **Totals** for any thing: how many, the average, how many of each star, and each criterion's average.

```python
from siliconie.ratings.interface import api as ratings

ratings.stats("commerce.item", item_id)   # {"count": 12, "average": Decimal("4.3"), "stars": [0, 1, 1, 3, 7], ...}
```
