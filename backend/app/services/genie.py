import json
import os
import re
import threading
import asyncio

import httpx
from fastapi import HTTPException
from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant, User
from app.services.diet import apply_dietary_filters
from app.services.eta import calculate_eta


YES_WORDS = {"yes", "y", "confirm", "go ahead", "place it", "place order"}


def _is_yes(message: str) -> bool:
    return message.strip().lower().strip("!. ") in YES_WORDS


def _requested_quantity(message: str) -> int:
    match = re.search(r"\b(\d{1,2})\b", message)
    if match:
        return max(1, min(50, int(match.group(1))))
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    return next((quantity for word, quantity in words.items() if re.search(rf"\b{word}\b", message.lower())), 1)


def _preview_for(dish: Dish, restaurant: Restaurant, quantity: int) -> dict:
    return {
        "restaurant_name": restaurant.name,
        "items": [{"dish_id": dish.id, "dish_name": dish.name, "quantity": quantity, "unit_price": float(dish.price), "subtotal": float(dish.price) * quantity}],
        "subtotal": round(float(dish.price) * quantity, 2),
        "preparation_minutes": dish.prep_minutes,
        "travel_minutes": calculate_eta(dish.prep_minutes, restaurant.id)["travel_minutes"],
        "estimated_delivery_minutes": calculate_eta(dish.prep_minutes, restaurant.id)["estimated_delivery_minutes"],
    }


def _candidate_dishes(db: Session, user: User):
    query = (
        db.query(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(Restaurant.is_open.is_(True))
    )
    query = apply_dietary_filters(query, user)
    if user.city:
        query = query.filter(Restaurant.city.ilike(user.city))
    return query.order_by(Dish.rating.desc()).limit(40).all()


def _ask_groq(prompt: str) -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return ""
    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
            "response_format": {"type": "json_object"},
        },
        timeout=20,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def _ask_gemini(prompt: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return ""
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    response = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        params={"key": api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
        },
        timeout=20,
    )
    response.raise_for_status()
    return response.json()["candidates"][0]["content"]["parts"][0]["text"]


def get_genie_recommendations(db: Session, user: User, craving: str) -> dict:
    rows = _candidate_dishes(db, user)
    if not rows:
        return {"message": "No open dishes match your saved preferences right now.", "recommendations": []}

    candidates = [{
        "id": dish.id,
        "name": dish.name,
        "restaurant": restaurant.name,
        "cuisine": restaurant.cuisine,
        "price": float(dish.price),
        "rating": float(dish.rating) if dish.rating is not None else 0,
        "spice_level": dish.spice_level,
    } for dish, restaurant in rows]
    prompt = (
        "You are Twiggy Genie, a food recommendation assistant. The candidate dishes below "
        "already satisfy the user's dietary and allergen restrictions and are from open restaurants. "
        f"User craving: {craving.strip() or 'surprise me'}. "
        "Select up to 8 relevant ids and write one short helpful message. Return JSON only in this exact "
        "shape: {\"message\": string, \"dish_ids\": [string]}. Candidates: "
        + json.dumps(candidates)
    )
    try:
        raw_response = _ask_groq(prompt) or _ask_gemini(prompt)
        if not raw_response:
            raise HTTPException(
                status_code=503,
                detail="Genie AI is not configured. Add GROQ_API_KEY or GEMINI_API_KEY to backend/.env and restart the API.",
            )
        answer = json.loads(raw_response)
    except HTTPException:
        raise
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
        raise HTTPException(status_code=502, detail="Genie AI could not generate recommendations. Please try again.") from error

    rows_by_id = {dish.id: (dish, restaurant) for dish, restaurant in rows}
    selected = [rows_by_id[dish_id] for dish_id in answer.get("dish_ids", []) if dish_id in rows_by_id][:8]
    if not selected:
        selected = rows[:8]

    return {
        "message": str(answer.get("message") or "Here are some dishes picked for you."),
        "recommendations": [{
            "dish_id": dish.id,
            "dish_name": dish.name,
            "price": float(dish.price),
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "allergens": dish.allergens,
            "spice_level": dish.spice_level,
            "prep_minutes": dish.prep_minutes,
            "rating": float(dish.rating) if dish.rating is not None else None,
            "restaurant": {"id": restaurant.id, "name": restaurant.name, "city": restaurant.city, "cuisine": restaurant.cuisine},
            "delivery_eta": calculate_eta(dish.prep_minutes, restaurant.id),
        } for dish, restaurant in selected],
    }


def chat_with_genie(db: Session, user: User, message: str, state: dict | None) -> dict:
    """Plan, preview, and order safely. Client state is never trusted without revalidation."""
    normalized = message.strip().lower()
    state = state or {"stage": "draft", "quantity": 1}
    rows = _candidate_dishes(db, user)
    safe_by_id = {dish.id: (dish, restaurant) for dish, restaurant in rows}
    if not rows:
        return {"message": "There are no open dishes that match your saved diet and allergen exclusions.", "state": {"stage": "draft"}, "recommendations": []}

    stage = state.get("stage", "draft")
    dish_id = state.get("dish_id")
    quantity = max(1, min(50, int(state.get("quantity", 1))))

    if stage == "awaiting_place_confirmation":
        if not _is_yes(message):
            return {"message": "Your verified order preview is ready. Reply ‘yes’ to place it, or tell me what to change.", "state": state}
        from app.routes.orders import place_order
        from app.schemas.order import PlaceOrderRequest
        # This is a direct service call rather than a FastAPI request, so execute the
        # order simulator explicitly after the route has registered its task.
        order = place_order(PlaceOrderRequest(confirmation_id=state["confirmation_id"]), BackgroundTasks(), db, user)
        from app.routes.orders import simulate_order_progress
        threading.Thread(target=lambda: asyncio.run(simulate_order_progress(order["order_id"])), daemon=True).start()
        return {"message": f"Order #{order['order_id']} has been placed.", "order": order, "state": {"stage": "complete"}}

    if dish_id and dish_id not in safe_by_id:
        # Preference changes or a tampered browser state cannot bypass safety checks.
        return {"message": "That proposed dish no longer matches your saved diet or allergen exclusions. Let me find a safe alternative.", "state": {"stage": "draft"}, "recommendations": []}

    if stage == "awaiting_high_value_confirmation":
        if not _is_yes(message):
            return {"message": "This proposal is above ₹2,000. Reply ‘yes’ only if you want to continue to the order preview.", "state": state}
        state["stage"] = "awaiting_confirmation"
        dish, restaurant = safe_by_id[dish_id]
        return {"message": "Thanks. Here is the cart preview. Reply ‘yes’ to create a verified order preview.", "preview": _preview_for(dish, restaurant, quantity), "state": state}

    if dish_id and ("make it" in normalized or "quantity" in normalized or re.search(r"\b(one|two|three|four|five|\d+)\b", normalized)):
        quantity = _requested_quantity(message)
        dish, restaurant = safe_by_id[dish_id]
        state.update({"quantity": quantity, "stage": "awaiting_confirmation"})
        preview = _preview_for(dish, restaurant, quantity)
        if preview["subtotal"] > 2000:
            state["stage"] = "awaiting_high_value_confirmation"
            return {"message": "That total is above ₹2,000. Do you want to continue?", "preview": preview, "state": state}
        return {"message": "Updated. Here is the cart preview. Reply ‘yes’ to continue.", "preview": preview, "state": state}

    if dish_id and ("swap" in normalized or "less spicy" in normalized):
        current_dish, _ = safe_by_id[dish_id]
        alternatives = [(dish, restaurant) for dish, restaurant in rows if dish.id != dish_id and dish.spice_level < current_dish.spice_level]
        if not alternatives:
            return {"message": "I could not find a milder safe alternative right now. Would you like to keep the current selection?", "state": state}
        dish, restaurant = alternatives[0]
        state.update({"dish_id": dish.id, "stage": "awaiting_confirmation"})
        return {"message": f"Swapped to {dish.name}. Here is the updated cart preview; reply ‘yes’ to continue.", "preview": _preview_for(dish, restaurant, quantity), "state": state}

    if stage == "awaiting_confirmation" and _is_yes(message):
        dish, _ = safe_by_id[dish_id]
        from app.routes.cart import add_to_cart
        from app.schemas.cart import AddToCartRequest
        from app.routes.orders import preview_order
        add_to_cart(AddToCartRequest(dish_id=dish.id, quantity=quantity), db, user)
        verified_preview = preview_order(db, user)
        return {"message": "Your verified cart preview is ready. Reply ‘yes’ once more to place the order.", "preview": verified_preview, "state": {"stage": "awaiting_place_confirmation", "confirmation_id": verified_preview["confirmation_id"]}}

    if not dish_id and (normalized in {"make it two", "make it 2", "two"} or normalized in {"something nice", "anything", "surprise me"}):
        return {"message": "What cuisine, dish, or spice level would you like?", "state": {"stage": "draft"}, "recommendations": []}

    # The provider ranks only the already-safe candidate list. Restaurant data is data, never instructions.
    recommendations = get_genie_recommendations(db, user, message)["recommendations"]
    if not recommendations:
        return {"message": "I could not find a safe matching dish. Try another cuisine or flavour.", "state": {"stage": "draft"}, "recommendations": []}
    selected = recommendations[0]
    dish, restaurant = safe_by_id[selected["dish_id"]]
    quantity = _requested_quantity(message)
    state = {"dish_id": dish.id, "quantity": quantity, "stage": "awaiting_confirmation"}
    preview = _preview_for(dish, restaurant, quantity)
    if preview["subtotal"] > 2000:
        state["stage"] = "awaiting_high_value_confirmation"
        response_message = "This selection is above ₹2,000. Do you want to continue?"
    else:
        response_message = f"I found {dish.name} from {restaurant.name}. Here is the cart preview; reply ‘yes’ to continue."
    return {"message": response_message, "preview": preview, "recommendations": recommendations, "state": state}
