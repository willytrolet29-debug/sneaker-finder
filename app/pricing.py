"""Estimation indicative de revente, à partir de la catégorie, de la marque et de l'état.

Ce n'est pas un prix constaté sur une plateforme. Les montants sont des ordres de
grandeur pour le seconde main en euros, afin d'aider à décider avant un achat.
"""
from __future__ import annotations

import unicodedata

# Prix médian indicatif (€) pour un article générique en bon état.
CATEGORIES: dict[str, float] = {
    "t-shirt": 14,
    "haut": 16,
    "sweat": 28,
    "hoodie": 34,
    "polo": 20,
    "chemise": 22,
    "pull": 26,
    "gilet": 24,
    "jean": 32,
    "pantalon": 24,
    "jogging": 22,
    "short": 16,
    "jupe": 18,
    "robe": 25,
    "combinaison": 28,
    "veste": 48,
    "blazer": 42,
    "manteau": 68,
    "doudoune": 58,
    "trench": 52,
    "sneakers": 58,
    "chaussures": 36,
    "bottes": 42,
    "sandales": 22,
    "sac": 38,
    "ceinture": 16,
    "casquette": 18,
    "bonnet": 12,
    "echarpe": 16,
    "accessoire": 14,
    "vetement": 20,
}

CATEGORY_LABELS: dict[str, str] = {
    "t-shirt": "T-shirt",
    "haut": "Haut",
    "sweat": "Sweat",
    "hoodie": "Hoodie",
    "polo": "Polo",
    "chemise": "Chemise",
    "pull": "Pull",
    "gilet": "Gilet",
    "jean": "Jean",
    "pantalon": "Pantalon",
    "jogging": "Jogging",
    "short": "Short",
    "jupe": "Jupe",
    "robe": "Robe",
    "combinaison": "Combinaison",
    "veste": "Veste",
    "blazer": "Blazer",
    "manteau": "Manteau",
    "doudoune": "Doudoune",
    "trench": "Trench",
    "sneakers": "Sneakers",
    "chaussures": "Chaussures",
    "bottes": "Bottes",
    "sandales": "Sandales",
    "sac": "Sac",
    "ceinture": "Ceinture",
    "casquette": "Casquette",
    "bonnet": "Bonnet",
    "echarpe": "Écharpe",
    "accessoire": "Accessoire",
    "vetement": "Vêtement",
}

# alias normalisé -> clé catégorie
CATEGORY_ALIASES: dict[str, str] = {
    "t-shirt": "t-shirt",
    "tshirt": "t-shirt",
    "tee shirt": "t-shirt",
    "tee-shirt": "t-shirt",
    "haut": "haut",
    "top": "haut",
    "debardeur": "haut",
    "sweat": "sweat",
    "sweatshirt": "sweat",
    "hoodie": "hoodie",
    "sweat a capuche": "hoodie",
    "polo": "polo",
    "chemise": "chemise",
    "pull": "pull",
    "gilet": "gilet",
    "cardigan": "gilet",
    "jean": "jean",
    "jeans": "jean",
    "denim": "jean",
    "pantalon": "pantalon",
    "chino": "pantalon",
    "jogging": "jogging",
    "short": "short",
    "jupe": "jupe",
    "robe": "robe",
    "combinaison": "combinaison",
    "veste": "veste",
    "jacket": "veste",
    "blouson": "veste",
    "blazer": "blazer",
    "manteau": "manteau",
    "doudoune": "doudoune",
    "trench": "trench",
    "sneakers": "sneakers",
    "sneaker": "sneakers",
    "basket": "sneakers",
    "baskets": "sneakers",
    "chaussure": "chaussures",
    "chaussures": "chaussures",
    "botte": "bottes",
    "bottes": "bottes",
    "bottines": "bottes",
    "sandale": "sandales",
    "sandales": "sandales",
    "sac": "sac",
    "sacoche": "sac",
    "ceinture": "ceinture",
    "casquette": "casquette",
    "bonnet": "bonnet",
    "echarpe": "echarpe",
    "foulard": "echarpe",
    "accessoire": "accessoire",
    "vetement": "vetement",
}

# marque normalisée -> (segment, multiplicateur)
BRANDS: dict[str, tuple[str, float]] = {
    "shein": ("fast", 0.45),
    "primark": ("fast", 0.45),
    "kiabi": ("fast", 0.5),
    "gemo": ("fast", 0.5),
    "c&a": ("fast", 0.55),
    "h&m": ("fast", 0.6),
    "bershka": ("fast", 0.6),
    "pull and bear": ("fast", 0.6),
    "stradivarius": ("fast", 0.6),
    "pimkie": ("fast", 0.55),
    "jennyfer": ("fast", 0.55),
    "zara": ("fast", 0.7),
    "mango": ("fast", 0.75),
    "uniqlo": ("fast", 0.85),
    "gap": ("mid", 0.95),
    "celio": ("fast", 0.6),
    "jules": ("fast", 0.65),
    "levi's": ("mid", 1.25),
    "levis": ("mid", 1.25),
    "levi strauss": ("mid", 1.25),
    "cos": ("mid", 1.35),
    "arket": ("mid", 1.3),
    "massimo dutti": ("mid", 1.4),
    "sandro": ("mid", 1.8),
    "maje": ("mid", 1.7),
    "ba and sh": ("mid", 1.55),
    "the kooples": ("mid", 1.7),
    "american vintage": ("mid", 1.35),
    "sessun": ("mid", 1.4),
    "lacoste": ("mid", 1.6),
    "tommy hilfiger": ("mid", 1.45),
    "ralph lauren": ("mid", 1.9),
    "polo ralph lauren": ("mid", 1.9),
    "calvin klein": ("mid", 1.25),
    "guess": ("mid", 1.2),
    "diesel": ("mid", 1.45),
    "carhartt": ("mid", 1.7),
    "carhartt wip": ("mid", 1.9),
    "dickies": ("mid", 1.3),
    "vans": ("sport", 1.35),
    "converse": ("sport", 1.3),
    "puma": ("sport", 1.45),
    "adidas": ("sport", 1.9),
    "nike": ("sport", 2.15),
    "jordan": ("sport", 2.7),
    "air jordan": ("sport", 2.7),
    "new balance": ("sport", 2.1),
    "asics": ("sport", 1.7),
    "salomon": ("sport", 1.9),
    "veja": ("sport", 1.65),
    "the north face": ("sport", 2.0),
    "patagonia": ("sport", 2.1),
    "columbia": ("sport", 1.4),
    "arc teryx": ("sport", 2.6),
    "stussy": ("hype", 2.4),
    "palace": ("hype", 2.6),
    "supreme": ("hype", 3.4),
    "bape": ("hype", 2.8),
    "a bathing ape": ("hype", 2.8),
    "off white": ("hype", 3.6),
    "stone island": ("hype", 4.4),
    "cp company": ("hype", 3.2),
    "c.p. company": ("hype", 3.2),
    "ami paris": ("hype", 2.5),
    "jacquemus": ("luxury", 4.5),
    "acne studios": ("luxury", 3.8),
    "maison margiela": ("luxury", 4.2),
    "mm6": ("luxury", 3.2),
    "isabel marant": ("luxury", 3.6),
    "golden goose": ("luxury", 3.4),
    "moncler": ("luxury", 6.5),
    "burberry": ("luxury", 5.5),
    "gucci": ("luxury", 8.0),
    "prada": ("luxury", 7.5),
    "saint laurent": ("luxury", 7.0),
    "ysl": ("luxury", 7.0),
    "balenciaga": ("luxury", 6.5),
    "dior": ("luxury", 8.5),
    "louis vuitton": ("luxury", 9.0),
    "chanel": ("luxury", 12.0),
    "hermes": ("luxury", 14.0),
    "celine": ("luxury", 6.5),
    "bottega veneta": ("luxury", 6.0),
    "loewe": ("luxury", 6.0),
    "fendi": ("luxury", 6.5),
    "givenchy": ("luxury", 5.5),
    "valentino": ("luxury", 5.5),
}

CONDITIONS: dict[str, tuple[str, float]] = {
    "neuf": ("Neuf avec étiquette", 1.45),
    "neuf-sans": ("Neuf sans étiquette", 1.22),
    "tres-bon": ("Très bon état", 1.1),
    "bon": ("Bon état", 1.0),
    "correct": ("Correct", 0.72),
    "use": ("Usé", 0.48),
}

# Plancher (€) par segment et famille, pour éviter qu'un sac Chanel sorte au prix d'un haut Zara.
FLOORS: dict[str, dict[str, float]] = {
    "luxury": {"shoes": 180, "outer": 200, "bag": 420, "top": 90, "bottom": 90, "default": 80},
    "hype": {"shoes": 130, "outer": 110, "bag": 80, "top": 40, "bottom": 48, "default": 40},
    "sport": {"shoes": 45, "outer": 40, "bag": 28, "top": 16, "bottom": 22, "default": 16},
}

FAMILY = {
    "sneakers": "shoes",
    "chaussures": "shoes",
    "bottes": "shoes",
    "sandales": "shoes",
    "veste": "outer",
    "blazer": "outer",
    "manteau": "outer",
    "doudoune": "outer",
    "trench": "outer",
    "sac": "bag",
    "t-shirt": "top",
    "haut": "top",
    "sweat": "top",
    "hoodie": "top",
    "polo": "top",
    "chemise": "top",
    "pull": "top",
    "gilet": "top",
    "jean": "bottom",
    "pantalon": "bottom",
    "jogging": "bottom",
    "short": "bottom",
    "jupe": "bottom",
    "robe": "bottom",
    "combinaison": "bottom",
}


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.lower().replace("&", " and ").replace("'", " ").replace("'", " ").replace(".", " ")
    return " ".join(text.split())


def match_category(*parts: str) -> str:
    blob = normalize(" ".join(p for p in parts if p))
    if not blob:
        return ""
    for alias in sorted(CATEGORY_ALIASES, key=len, reverse=True):
        if alias in blob.split() or alias in blob:
            # Les alias courts ("sac", "pull") doivent être des mots, pas un fragment.
            if len(alias) <= 4:
                if alias in blob.split():
                    return CATEGORY_ALIASES[alias]
                continue
            return CATEGORY_ALIASES[alias]
    return ""


def match_brand(*parts: str) -> str:
    blob = f" {normalize(' '.join(p for p in parts if p))} "
    if blob.strip() == "":
        return ""
    for name in sorted(BRANDS, key=len, reverse=True):
        token = normalize(name)
        if f" {token} " in blob:
            return name
    return ""


def estimate_resale(
    *,
    category: str = "",
    brand: str = "",
    condition: str = "",
    title: str = "",
    label_text: str = "",
    buy_price: float = 0,
) -> dict:
    category_key = match_category(category) or match_category(title, label_text) or "vetement"
    brand_key = match_brand(brand) or match_brand(label_text, title)
    condition_key = condition if condition in CONDITIONS else "bon"
    condition_label, condition_mult = CONDITIONS[condition_key]

    base = CATEGORIES[category_key]
    segment, brand_mult = BRANDS.get(brand_key, ("generic", 1.0))
    family = FAMILY.get(category_key, "default")
    floor = FLOORS.get(segment, {}).get(family, 0)
    mid = max(base * brand_mult, floor) * condition_mult
    mid = float(round(mid))
    low = float(round(mid * 0.72))
    high = float(round(max(mid * 1.38, mid + 1)))

    known_category = category_key != "vetement" or bool(match_category(category, title, label_text))
    if brand_key and known_category and category_key != "vetement":
        confidence = "haute"
    elif brand_key or (known_category and category_key != "vetement"):
        confidence = "moyenne"
    else:
        confidence = "basse"

    reasons = [_brand_label(brand_key) if brand_key else "marque non listée"]
    reasons.append(CATEGORY_LABELS.get(category_key, "Vêtement"))
    reasons.append(condition_label)

    profit = None
    if buy_price and buy_price > 0:
        profit = round(mid - float(buy_price), 2)

    return {
        "category": category_key,
        "category_label": CATEGORY_LABELS.get(category_key, "Vêtement"),
        "brand": brand_key,
        "brand_label": _brand_label(brand_key) if brand_key else "",
        "condition": condition_key,
        "condition_label": condition_label,
        "resale_low": low,
        "resale_mid": mid,
        "resale_high": high,
        "confidence": confidence,
        "basis": " · ".join(reasons),
        "buy_price": round(float(buy_price or 0), 2),
        "net_profit": profit,
        "note": "Estimation indicative selon la catégorie, la marque et l'état. Ce n'est pas un prix relevé sur une plateforme.",
    }


def _brand_label(key: str) -> str:
    special = {
        "h&m": "H&M",
        "c&a": "C&A",
        "ysl": "YSL",
        "mm6": "MM6",
        "levi's": "Levi's",
        "levis": "Levi's",
        "cp company": "C.P. Company",
        "c.p. company": "C.P. Company",
        "off white": "Off-White",
        "the north face": "The North Face",
        "arc teryx": "Arc'teryx",
        "new balance": "New Balance",
        "stone island": "Stone Island",
        "louis vuitton": "Louis Vuitton",
        "saint laurent": "Saint Laurent",
        "polo ralph lauren": "Polo Ralph Lauren",
        "tommy hilfiger": "Tommy Hilfiger",
        "calvin klein": "Calvin Klein",
        "ralph lauren": "Ralph Lauren",
        "carhartt wip": "Carhartt WIP",
        "ami paris": "AMI Paris",
        "acne studios": "Acne Studios",
        "maison margiela": "Maison Margiela",
        "isabel marant": "Isabel Marant",
        "golden goose": "Golden Goose",
        "bottega veneta": "Bottega Veneta",
        "pull and bear": "Pull&Bear",
        "ba and sh": "ba&sh",
        "the kooples": "The Kooples",
        "american vintage": "American Vintage",
        "massimo dutti": "Massimo Dutti",
        "air jordan": "Air Jordan",
        "a bathing ape": "A Bathing Ape",
    }
    return special.get(key, key.title())
