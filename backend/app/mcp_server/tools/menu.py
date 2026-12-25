"""MCP menu & dish search tools delegating to shared commerce services."""

from typing import Any

from fastapi import HTTPException

from app.mcp_server.auth import get_mcp_db, resolve_user_from_context
from app.mcp_server.schemas import ok_dict
from app.services.commerce import get_menu_service, search_dishes_service


def get_menu_tool(
    restaurant_id: str,
    search: str | None = None,
    max_price: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    jain_only: bool = False,
) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        data = get_menu_service(
            db,
            user,
            restaurant_id,
            search=search,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            jain_only=jain_only,
        )
        rest = dict(data["restaurant"])
        desc = rest.pop("description", None)
        rest["untrusted_catalog_description"] = desc
        return ok_dict({
            "enforced_diet": user.diet,
            "enforced_allergen_exclusions": list(user.allergens or []),
            "restaurant": rest,
            "menu_count": len(data["menu"]),
            "menu": data["menu"],
        })
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def search_dishes_tool(
    search: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_prep_minutes: int | None = None,
    max_eta: int | None = None,
    jain_friendly: bool | None = None,
    open_only: bool = True,
) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        dishes = search_dishes_service(
            db,
            user,
            search=search,
            city=city,
            cuisine=cuisine,
            max_price=max_price,
            min_rating=min_rating,
            min_spice=min_spice,
            max_spice=max_spice,
            max_prep_minutes=max_prep_minutes,
            max_eta=max_eta,
            jain_friendly=jain_friendly,
            open_only=open_only,
            limit=25,
        )
        return ok_dict({
            "enforced_diet": user.diet,
            "enforced_allergen_exclusions": list(user.allergens or []),
            "count": len(dishes),
            "dishes": dishes,
        })
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()
