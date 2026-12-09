"""Zero-shot label sets for FashionCLIP.

Each label has one or more natural-language descriptions; the model scores the
photo against all of them and the scores are aggregated per label. Changing the
wording here changes the model's behaviour, so every set is covered by the
validation script (`scripts/validate_vision.py`).
"""

from __future__ import annotations

# garment_type -> (category, description)
GARMENT_TYPES: dict[str, tuple[str, str]] = {
    "t-shirt": ("top", "a t-shirt"),
    "shirt": ("top", "a button-up shirt"),
    "blouse": ("top", "a blouse"),
    "sweater": ("top", "a knitted sweater"),
    "tank top": ("top", "a sleeveless tank top"),
    "crop top": ("top", "a crop top"),
    "kurti": ("top", "an Indian kurti tunic top"),
    "jeans": ("bottom", "a pair of denim jeans"),
    "trousers": ("bottom", "a pair of trousers"),
    "skirt": ("bottom", "a skirt"),
    "shorts": ("bottom", "a pair of shorts"),
    "leggings": ("bottom", "a pair of leggings"),
    "palazzo": ("bottom", "wide-leg palazzo pants"),
    "dress": ("dress", "a dress"),
    "gown": ("dress", "an evening gown"),
    "jumpsuit": ("dress", "a jumpsuit"),
    "saree": ("dress", "a saree"),
    "anarkali": ("dress", "an anarkali suit"),
    "jacket": ("outerwear", "a jacket"),
    "coat": ("outerwear", "a long coat"),
    "blazer": ("outerwear", "a blazer"),
    "cardigan": ("outerwear", "a cardigan"),
    "hoodie": ("outerwear", "a hooded sweatshirt"),
    "sneakers": ("shoes", "a pair of sneakers"),
    "heels": ("shoes", "a pair of high-heeled shoes"),
    "sandals": ("shoes", "a pair of sandals"),
    "boots": ("shoes", "a pair of boots"),
    "flats": ("shoes", "a pair of flat shoes"),
    "handbag": ("accessory", "a handbag"),
    "scarf": ("accessory", "a scarf"),
    "belt": ("accessory", "a belt"),
    "jewellery": ("accessory", "a piece of jewellery"),
    "watch": ("accessory", "a wrist watch"),
    "sunglasses": ("accessory", "a pair of sunglasses"),
}

# Whole-photo scene types, used to tell a flat garment photo from a person photo.
SCENES: dict[str, str] = {
    "single_garment": "a product photo of a single piece of clothing on a plain background",
    "person": "a photo of a person wearing a complete outfit",
    "hanger": "a piece of clothing on a hanger",
    "mannequin": "clothing displayed on a mannequin",
}

PATTERNS: dict[str, list[str]] = {
    "solid": ["a plain solid-colour garment with no pattern"],
    "striped": ["a striped garment"],
    "checked": ["a checked plaid garment", "a gingham check garment"],
    "floral": ["a garment with a floral print"],
    "printed": ["a garment with a polka dot print", "a garment with an abstract graphic print", "a garment with an animal print"],
    "textured": ["a knitted or ribbed textured garment"],
}

STYLES: dict[str, list[str]] = {
    "casual": ["casual everyday clothing"],
    "minimal": ["minimalist clothing in simple clean lines"],
    "elegant": ["elegant sophisticated clothing"],
    "formal": ["formal business clothing"],
    "sporty": ["sporty athletic clothing"],
    "traditional": ["traditional Indian ethnic clothing"],
    "boho": ["bohemian free-spirited clothing"],
    "street": ["trendy streetwear clothing"],
    "romantic": ["romantic feminine clothing"],
}

OCCASIONS: dict[str, list[str]] = {
    "casual": ["clothing for relaxed everyday wear"],
    "office": ["clothing for the office and work"],
    "party": ["clothing for a party or night out"],
    "traditional": ["clothing for a traditional festival or wedding"],
    "date": ["clothing for a romantic date"],
    "travel": ["comfortable clothing for travelling"],
}

SEASONS: dict[str, list[str]] = {
    "summer": ["lightweight clothing for hot summer weather"],
    "winter": ["warm heavy clothing for cold winter weather"],
    "spring": ["light clothing for mild spring weather"],
    "autumn": ["layered clothing for cool autumn weather"],
}

# Zero-shot outfit coordination: how well do two pieces read together as one look?
COORDINATION_POSITIVE = [
    "a well-coordinated stylish outfit",
    "a flattering outfit with harmonious colours",
    "a fashionable matching outfit",
]
COORDINATION_NEGATIVE = [
    "a badly mismatched outfit",
    "an outfit with clashing colours",
    "an unstylish uncoordinated outfit",
]

TEMPLATE = "a photo of {}"
