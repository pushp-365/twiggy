from app.models import Dish, User


def dish_is_allowed(dish: Dish, user: User) -> bool:
    """Return whether a dish satisfies the user's dietary and allergen limits."""
    allergens = {item.strip().lower() for item in (user.allergens or []) if item.strip()}
    dish_allergens = {item.strip().lower() for item in (dish.allergens or []) if item.strip()}

    if allergens.intersection(dish_allergens):
        return False

    if user.diet == "veg":
        return dish.veg_type == "veg"
    if user.diet == "eggetarian":
        return dish.veg_type in {"veg", "egg"}
    if user.diet == "jain":
        return bool(dish.jain_friendly)
    return True


def apply_dietary_filters(query, user: User):
    """Apply the database equivalent of dish_is_allowed to a Dish query."""
    if user.diet == "veg":
        query = query.filter(Dish.veg_type == "veg")
    elif user.diet == "eggetarian":
        query = query.filter(Dish.veg_type.in_(["veg", "egg"]))
    elif user.diet == "jain":
        query = query.filter(Dish.jain_friendly.is_(True))

    allergens = [item.strip().lower() for item in (user.allergens or []) if item.strip()]
    if allergens:
        query = query.filter(~Dish.allergens.overlap(allergens))
    return query
