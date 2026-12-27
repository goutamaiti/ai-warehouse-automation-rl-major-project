"""What is in the packages on the live floor.

The weights are illustrative round numbers, not data from a real warehouse, and
nothing under ``data/`` was measured with them. They exist so a delivery on the
live floor is something in particular: a heavier product costs the robot more
battery per move while it is carried.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    """One kind of product a robot can be sent to collect."""

    product_id: str
    label: str
    weight_kg: float

    def to_dict(self) -> dict:
        return {"id": self.product_id, "label": self.label, "weight_kg": self.weight_kg}


PRODUCTS: dict[str, Product] = {
    p.product_id: p
    for p in (
        Product("clothing", "Clothing", 1.0),
        Product("electronics", "Electronics", 3.0),
        Product("books", "Books", 6.0),
        Product("groceries", "Groceries", 9.0),
        Product("tools", "Tools", 14.0),
        Product("water", "Bottled water", 20.0),
    )
}

#: Extra share of the battery cost of a move, per kilogram carried. An
#: assumption, like the weights: the heaviest product adds 40%, which stays
#: inside the 2x margin the route planner keeps when it decides to recharge.
LOAD_COST_PER_KG = 0.02

#: Which products the orders are drawn from.
PRODUCT_MIXES: dict[str, tuple[str, ...]] = {
    "mixed": tuple(PRODUCTS),
    "light": ("clothing", "electronics"),
    "heavy": ("groceries", "tools", "water"),
}
