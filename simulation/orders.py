"""Products and the orders for them."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    id: str
    label: str
    weight_kg: float

    def to_dict(self) -> dict:
        return {"id": self.id, "label": self.label, "weight_kg": self.weight_kg}


#: The weights are made-up round numbers within what the robot can carry (9 kg).
PRODUCTS = {
    p.id: p
    for p in (
        Product("clothing", "Clothing", 1.0),
        Product("electronics", "Electronics", 2.0),
        Product("books", "Books", 4.0),
        Product("groceries", "Groceries", 6.0),
        Product("tools", "Tools", 8.0),
        Product("water", "Bottled water", 9.0),
    )
}

PRODUCT_MIXES = {
    "mixed": tuple(PRODUCTS),
    "light": ("clothing", "electronics"),
    "heavy": ("groceries", "tools", "water"),
}


@dataclass
class Order:
    """One product to fetch. Times are seconds on the warehouse clock."""

    id: int
    pickup: int             # index into the floor's pick points
    station: int            # index into the floor's packing stations
    product: str
    urgent: bool
    placed: float
    status: str = "waiting"  # waiting, assigned, carried, delivered
    robot: int | None = None
    delivered: float | None = None

    @property
    def weight_kg(self) -> float:
        return PRODUCTS[self.product].weight_kg

    def to_dict(self) -> dict:
        return {
            "id": self.id, "pickup": self.pickup, "station": self.station, "product": self.product,
            "urgent": self.urgent, "status": self.status, "robot": self.robot,
            "placed": round(self.placed, 1),
            "delivered": None if self.delivered is None else round(self.delivered, 1),
        }
