from app.models import Dish, User

# Map common user/plural spellings to canonical dataset allergen keys.
ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "nut": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "gluten": "gluten",
    "wheat": "gluten",
    "shellfish": "shellfish",
    "shellfishes": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
}


def normalize_allergen(value: str) -> str:
    cleaned = " ".join(value.strip().lower().replace("-", " ").split())
    if not cleaned:
        return ""
    return ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_"))


def normalize_allergens(values: list[str] | None) -> list[str]:
    if not values:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        if not item:
            continue
        for part in str(item).split(","):
            norm = normalize_allergen(part)
            if norm and norm not in seen:
                seen.add(norm)
                result.append(norm)
    return sorted(result)


def find_conflicting_allergens(dish_allergens: list[str] | None, user_allergens: list[str] | None) -> list[str]:
    user_set = set(normalize_allergens(user_allergens))
    if not user_set:
        return []
    dish_set = set(normalize_allergens(dish_allergens))
    return sorted(user_set.intersection(dish_set))


def dish_is_allowed(dish: Dish, user: User) -> bool:
    """Return whether a dish satisfies the user's dietary and allergen limits."""
    if find_conflicting_allergens(getattr(dish, "allergens", None), getattr(user, "allergens", None)):
        return False

    diet = (getattr(user, "diet", "") or "").strip().lower()
    veg_type = (getattr(dish, "veg_type", "") or "").strip().lower()
    if diet == "veg":
        return veg_type == "veg"
    if diet == "eggetarian":
        return veg_type in {"veg", "egg"}
    if diet == "jain":
        return bool(getattr(dish, "jain_friendly", False))
    return True


def apply_dietary_filters(query, user: User):
    """Apply the database equivalent of dish_is_allowed to a Dish query."""
    diet = (getattr(user, "diet", "") or "").strip().lower()
    if diet == "veg":
        query = query.filter(Dish.veg_type == "veg")
    elif diet == "eggetarian":
        query = query.filter(Dish.veg_type.in_(["veg", "egg"]))
    elif diet == "jain":
        query = query.filter(Dish.jain_friendly.is_(True))

    allergens = normalize_allergens(getattr(user, "allergens", None))
    if allergens:
        query = query.filter(~Dish.allergens.overlap(allergens))
    return query
