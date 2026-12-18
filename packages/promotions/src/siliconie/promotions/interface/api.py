"""Promotions for other packages that sell.

    from siliconie.promotions.interface import api as promotions

    priced = promotions.price(place, buyer, "TZS", [{"key": "1", "item": item_id, "categories": [...],
                                                       "quantity": "2", "unit_price": "1000"}], code="SAVE10")
    promotions.redeem(there, "shop.order:<id>", buyer, priced.applied)   # count the uses, once placed
    promotions.release("shop.order:<id>")                                # give them back, once called off
"""
from __future__ import annotations

from ..application.pricing import price, redeem, release

__all__ = ["price", "redeem", "release"]
