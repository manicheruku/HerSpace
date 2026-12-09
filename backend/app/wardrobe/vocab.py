"""Controlled vocabularies shared by schemas, analysis and the matching engine."""

from typing import Literal

Category = Literal["top", "bottom", "dress", "outerwear", "shoes", "accessory"]
Pattern = Literal["solid", "striped", "checked", "floral", "printed", "textured"]
Style = Literal[
    "casual", "minimal", "elegant", "formal", "sporty", "traditional", "boho", "street", "romantic"
]
Occasion = Literal["casual", "office", "party", "traditional", "date", "travel"]
Season = Literal["spring", "summer", "autumn", "winter"]
ItemStatus = Literal["available", "laundry", "unavailable"]

CATEGORIES: tuple[str, ...] = ("top", "bottom", "dress", "outerwear", "shoes", "accessory")
PATTERNS: tuple[str, ...] = ("solid", "striped", "checked", "floral", "printed", "textured")
STYLES: tuple[str, ...] = (
    "casual", "minimal", "elegant", "formal", "sporty", "traditional", "boho", "street", "romantic",
)
OCCASIONS: tuple[str, ...] = ("casual", "office", "party", "traditional", "date", "travel")
SEASONS: tuple[str, ...] = ("spring", "summer", "autumn", "winter")

# Keyword hints used to suggest a category from a file or item name.
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "dress": ("dress", "gown", "kurti", "anarkali", "saree", "sari", "lehenga", "jumpsuit", "frock", "maxi"),
    "bottom": ("jeans", "trouser", "pant", "skirt", "shorts", "legging", "palazzo", "jogger", "culotte", "denim"),
    "outerwear": ("jacket", "coat", "blazer", "cardigan", "hoodie", "sweater", "shrug", "cape", "puffer", "shawl"),
    "shoes": ("shoe", "sneaker", "heel", "sandal", "boot", "loafer", "flat", "flip", "slipper", "mule"),
    "accessory": ("bag", "scarf", "belt", "watch", "earring", "necklace", "bracelet", "hat", "cap", "sunglass", "purse", "stole"),
    "top": ("shirt", "tee", "t-shirt", "blouse", "top", "tank", "crop", "tunic", "polo", "camisole", "bodysuit"),
}

# Occasions a style naturally suits; used to pre-fill suggestions and to score fit.
STYLE_OCCASIONS: dict[str, tuple[str, ...]] = {
    "casual": ("casual", "travel", "date"),
    "minimal": ("casual", "office", "date", "travel"),
    "elegant": ("office", "party", "date"),
    "formal": ("office", "party"),
    "sporty": ("casual", "travel"),
    "traditional": ("traditional", "party"),
    "boho": ("casual", "date", "travel"),
    "street": ("casual", "party"),
    "romantic": ("date", "party"),
}

# Styles that sit well together (symmetric). Same style is always compatible.
STYLE_AFFINITY: dict[frozenset[str], float] = {
    frozenset({"casual", "minimal"}): 0.85,
    frozenset({"casual", "sporty"}): 0.8,
    frozenset({"casual", "street"}): 0.85,
    frozenset({"casual", "boho"}): 0.8,
    frozenset({"minimal", "elegant"}): 0.9,
    frozenset({"minimal", "formal"}): 0.85,
    frozenset({"minimal", "boho"}): 0.65,
    frozenset({"minimal", "street"}): 0.7,
    frozenset({"elegant", "formal"}): 0.95,
    frozenset({"elegant", "romantic"}): 0.85,
    frozenset({"elegant", "traditional"}): 0.7,
    frozenset({"romantic", "boho"}): 0.8,
    frozenset({"romantic", "casual"}): 0.7,
    frozenset({"street", "sporty"}): 0.85,
    frozenset({"traditional", "boho"}): 0.55,
    frozenset({"formal", "sporty"}): 0.2,
    frozenset({"formal", "street"}): 0.25,
    frozenset({"traditional", "sporty"}): 0.2,
    frozenset({"traditional", "street"}): 0.3,
    frozenset({"traditional", "casual"}): 0.4,
    frozenset({"formal", "casual"}): 0.45,
    frozenset({"formal", "boho"}): 0.35,
}
