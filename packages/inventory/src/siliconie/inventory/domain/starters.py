"""Starter catalogues: a kind of business's usual categories, extra fields and a few items, for a place to begin
from instead of an empty inventory. Applying one makes what the place does not have yet; its items are drafts,
with prices in TZS to change before publishing. Each item is a row in the shape importing takes."""
from __future__ import annotations

from typing import Any

STARTERS: dict[str, dict[str, Any]] = {
    "pharmacy": {
        "name": "Pharmacy",
        "description": "Medicines, first aid and personal care, counted in stock with batches to watch expiry.",
        "fields": [
            {"key": "prescription", "label": "Needs a prescription", "kind": "flag"},
            {"key": "strength", "label": "Strength", "kind": "text"},
        ],
        "rows": [
            {"title": "Paracetamol 500mg (10 tablets)", "category": "Medicines / Pain relief", "unit": "pack",
             "base_price": "1000", "tracked": True, "tags": "pain,fever"},
            {"title": "Amoxicillin 250mg (21 capsules)", "category": "Medicines / Antibiotics", "unit": "pack",
             "base_price": "4500", "tracked": True, "tags": "prescription"},
            {"title": "Oral rehydration salts", "category": "Medicines / Stomach", "unit": "sachet",
             "base_price": "500", "tracked": True},
            {"title": "Bandage roll 7.5cm", "category": "First aid", "unit": "roll", "base_price": "1500",
             "tracked": True},
            {"title": "Hand sanitiser 250ml", "category": "Personal care", "unit": "bottle", "base_price": "3500",
             "tracked": True},
            {"title": "Blood pressure check", "kind": "service", "category": "Services", "unit": "visit",
             "base_price": "2000"},
        ],
    },
    "grocery": {
        "name": "Grocery (duka)",
        "description": "Food, drinks and household goods, counted in stock.",
        "fields": [{"key": "origin", "label": "Where it comes from", "kind": "text"}],
        "rows": [
            {"title": "Rice 1kg", "category": "Food / Grains", "unit": "kg", "base_price": "3500", "tracked": True},
            {"title": "Maize flour 2kg", "category": "Food / Grains", "unit": "pack", "base_price": "4000",
             "tracked": True},
            {"title": "Sugar 1kg", "category": "Food / Baking", "unit": "kg", "base_price": "3200", "tracked": True},
            {"title": "Cooking oil 1L", "category": "Food / Oils", "unit": "bottle", "base_price": "6500",
             "tracked": True},
            {"title": "Soda 500ml", "category": "Drinks", "unit": "bottle", "base_price": "1000", "tracked": True},
            {"title": "Bar soap", "category": "Household", "unit": "bar", "base_price": "1500", "tracked": True},
            {"title": "Airtime top-up", "kind": "digital", "category": "Services", "base_price": "1000"},
        ],
    },
    "salon": {
        "name": "Salon and barber",
        "description": "Services booked by the hour, and products sold over the counter.",
        "fields": [{"key": "hair_type", "label": "Hair type", "kind": "choice",
                    "choices": ["natural", "relaxed", "braids", "any"]}],
        "rows": [
            {"title": "Haircut", "kind": "service", "category": "Services / Hair", "unit": "visit",
             "base_price": "5000"},
            {"title": "Braiding", "kind": "service", "category": "Services / Hair", "unit": "visit",
             "base_price": "25000"},
            {"title": "Manicure", "kind": "service", "category": "Services / Nails", "unit": "visit",
             "base_price": "10000"},
            {"title": "Hair oil 100ml", "category": "Products", "unit": "bottle", "base_price": "8000",
             "tracked": True},
        ],
    },
    "hardware": {
        "name": "Hardware store",
        "description": "Building materials and tools, counted in stock, some sold by weight or length.",
        "fields": [{"key": "size", "label": "Size", "kind": "text"}],
        "rows": [
            {"title": "Cement 50kg", "category": "Building / Cement", "unit": "bag", "base_price": "17000",
             "tracked": True},
            {"title": "Iron sheet 3m", "category": "Building / Roofing", "unit": "sheet", "base_price": "28000",
             "tracked": True},
            {"title": "Nails 3 inch", "category": "Building / Fixings", "unit": "kg", "base_price": "4000",
             "tracked": True},
            {"title": "Paint 4L", "category": "Paint", "unit": "tin", "base_price": "35000", "tracked": True},
            {"title": "Hammer", "category": "Tools", "unit": "piece", "base_price": "12000", "tracked": True},
        ],
    },
    "restaurant": {
        "name": "Restaurant and café",
        "description": "Meals and drinks, made to order (not counted in stock).",
        "fields": [{"key": "spicy", "label": "Spicy", "kind": "flag"}],
        "rows": [
            {"title": "Chips mayai", "category": "Meals", "unit": "plate", "base_price": "4000"},
            {"title": "Pilau with beef", "category": "Meals", "unit": "plate", "base_price": "7000"},
            {"title": "Ugali and fish", "category": "Meals", "unit": "plate", "base_price": "8000"},
            {"title": "Chai", "category": "Drinks", "unit": "cup", "base_price": "1000"},
            {"title": "Fresh juice", "category": "Drinks", "unit": "glass", "base_price": "2500"},
        ],
    },
    "tutoring": {
        "name": "Tutoring and courses",
        "description": "Lessons booked by the hour, and learning material to download.",
        "fields": [{"key": "level", "label": "Level", "kind": "choice",
                    "choices": ["primary", "secondary", "college", "adult"]}],
        "rows": [
            {"title": "Maths lesson (1 hour)", "kind": "service", "category": "Lessons", "unit": "hour",
             "base_price": "10000"},
            {"title": "English lesson (1 hour)", "kind": "service", "category": "Lessons", "unit": "hour",
             "base_price": "10000"},
            {"title": "Revision notes (PDF)", "kind": "digital", "category": "Material", "base_price": "3000"},
        ],
    },
}


def listing() -> list[dict[str, Any]]:
    """Every starter: its code, name, description, and how many categories, fields and items it brings."""
    out = []
    for code, s in STARTERS.items():
        cats = {r["category"] for r in s["rows"] if r.get("category")}
        out.append({"code": code, "name": s["name"], "description": s["description"], "categories": len(cats),
                     "fields": len(s["fields"]), "items": len(s["rows"])})
    return out
