"""Twiggy's authenticated stdio MCP server.

Set TWIGGY_MCP_TOKEN to a normal Twiggy bearer token before connecting a client.
The server delegates to the HTTP API, so API validation, user ownership, dietary
guards and confirmation-id checks remain the single source of truth.
"""

import os
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer


API_URL = os.getenv("TWIGGY_API_URL", "http://127.0.0.1:8000").rstrip("/")
mcp = MCPServer(
    "twiggy-genie",
    title="Twiggy Genie",
    description="Safe, authenticated food discovery and ordering tools.",
    instructions="Use preview_order before place_order. Never suggest items outside the returned safe menu.",
)


async def _api(method: str, path: str, *, params: dict[str, Any] | None = None, body: dict[str, Any] | None = None) -> Any:
    token = os.getenv("TWIGGY_MCP_TOKEN")
    if not token:
        raise ValueError("TWIGGY_MCP_TOKEN is required; create it by signing in through Twiggy first.")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.request(method, f"{API_URL}{path}", params=params, json=body, headers={"Authorization": f"Bearer {token}"})
    if response.is_error:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise ValueError(f"Twiggy API {response.status_code}: {detail}")
    return response.json()


@mcp.tool(description="Search currently open restaurants matching saved diet and allergen safety rules.")
async def search_restaurants(search: str = "", cuisine: str = "", city: str = "", min_rating: float | None = None, price_band: int | None = None) -> list[dict[str, Any]]:
    return await _api("GET", "/restaurants", params={"search": search or None, "cuisine": cuisine or None, "city": city or None, "min_rating": min_rating, "price_band": price_band, "is_open": True})


@mcp.tool(description="Get a restaurant menu filtered by the authenticated user's dietary and allergen restrictions.")
async def get_menu(restaurant_id: str) -> dict[str, Any]:
    return await _api("GET", f"/restaurants/{restaurant_id}/menu")


@mcp.tool(description="Find diet-safe dishes from open restaurants by cuisine, price, rating, and preparation time.")
async def search_dishes(cuisine: str = "", city: str = "", max_price: float | None = None, min_rating: float | None = None, max_prep_minutes: int | None = None) -> list[dict[str, Any]]:
    return await _api("GET", "/dishes/search", params={"cuisine": cuisine or None, "city": city or None, "max_price": max_price, "min_rating": min_rating, "max_prep_minutes": max_prep_minutes, "open_only": True})


@mcp.tool(description="View the authenticated user's persisted cart.")
async def view_cart() -> dict[str, Any]:
    return await _api("GET", "/cart/")


@mcp.tool(description="Add a dish to the authenticated user's cart. The server enforces diet, allergens, availability, and one restaurant per cart.")
async def add_to_cart(dish_id: str, quantity: int = 1) -> dict[str, Any]:
    return await _api("POST", "/cart/add", body={"dish_id": dish_id, "quantity": quantity})


@mcp.tool(description="Change a persisted cart item's quantity.")
async def update_cart_item(dish_id: str, quantity: int) -> dict[str, Any]:
    return await _api("PATCH", f"/cart/update/{dish_id}", body={"quantity": quantity})


@mcp.tool(description="Remove a dish from the authenticated user's persisted cart.")
async def remove_from_cart(dish_id: str) -> dict[str, Any]:
    return await _api("DELETE", f"/cart/remove/{dish_id}")


@mcp.tool(description="Generate the mandatory, short-lived server order preview and confirmation id. Show it to the user before ordering.")
async def preview_order() -> dict[str, Any]:
    return await _api("POST", "/orders/preview")


@mcp.tool(description="Place an order only with the unexpired confirmation id returned by preview_order for this user.")
async def place_order(confirmation_id: str) -> dict[str, Any]:
    return await _api("POST", "/orders/place", body={"confirmation_id": confirmation_id})


@mcp.tool(description="List prior orders belonging to the authenticated user.")
async def list_orders() -> list[dict[str, Any]]:
    return await _api("GET", "/orders")


@mcp.tool(description="Track the authenticated user's order and its current lifecycle status.")
async def track_order(order_id: int) -> dict[str, Any]:
    return await _api("GET", f"/orders/{order_id}")


if __name__ == "__main__":
    mcp.run(transport="stdio")
