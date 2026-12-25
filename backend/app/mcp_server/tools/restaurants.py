"""MCP restaurant discovery tool delegating to shared commerce services."""

from typing import Any

from fastapi import HTTPException

from app.mcp_server.auth import get_mcp_db, resolve_user_from_context
from app.mcp_server.schemas import ok_dict
from app.services.commerce import search_restaurants_service


def search_restaurants_tool(
    search: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    budget: float | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    price_band: int | None = None,
    open_only: bool = True,
) -> dict[str, Any]:
    """Search restaurants using the authenticated user's profile and safety rules.

    Note: `diet` is accepted for transparency, but the backend ALWAYS enforces
    the user's stored dietary & allergen restrictions so an assistant can never
    weaken safety constraints.
    """
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        restaurants = search_restaurants_service(
            db,
            user,
            search=search,
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            max_price=budget,
            max_eta=max_eta,
            price_band=price_band,
            open_only=open_only,
            limit=30,
        )
        # Strip description from MCP payload or keep as explicitly labelled untrusted data.
        safe_restaurants = []
        for r in restaurants:
            safe_restaurants.append({
                "id": r["id"],
                "name": r["name"],
                "city": r["city"],
                "cuisine": r["cuisine"],
                "rating": r["rating"],
                "open_hours": r["open_hours"],
                "is_open": r["is_open"],
                "price_band": r["price_band"],
                "minimum_price": r["minimum_price"],
                "maximum_price": r["maximum_price"],
                "safe_dish_count": r["safe_dish_count"],
                "distance_km": r["distance_km"],
                "estimated_delivery_minutes": r["estimated_delivery_minutes"],
                "eta_status": r["eta_status"],
                "untrusted_catalog_description": r.get("description"),
            })
        return ok_dict({
            "enforced_diet": user.diet,
            "enforced_allergen_exclusions": list(user.allergens or []),
            "requested_diet_note": (
                f"Stored diet '{user.diet}' enforced (ignored weaker request '{diet}')."
                if diet and diet.strip().lower() != user.diet.lower()
                else None
            ),
            "count": len(safe_restaurants),
            "restaurants": safe_restaurants,
        })
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()
