# siliconie-fx

Exchange rates and conversion between currencies.

- **Rates** say what one unit of a currency is worth in another, from a moment on. Platform staff keep the
  platform's rates; a place can keep its own, which win for that place.
- **The rate in force** at a moment is the latest one recorded from before it. If only the opposite pair is known
  (TZS→USD when USD→TZS is asked), its inverse is used.
- **Converting** keeps the original amount and says which rate was used, so a record can show both.

```python
from siliconie.fx.interface import api as fx

fx.convert(place, Decimal("100"), "USD", "TZS")   # {"amount": Decimal("270000.00"), "rate": ..., ...}
fx.rate(place, "USD", "TZS")                     # Decimal or None
```

Rates are typed in by people or brought by a plug-in for a source (`fx.source`); none is built in yet.
