import math
import os

EARTH_RADIUS_KM = 6371.0

# Dataset city centroids (mean of restaurant coordinates in restaurants.json).
CITY_DEFAULT_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.96801, 77.58710),
    "bangalore": (12.96801, 77.58710),
    "chennai": (13.06893, 80.27467),
    "delhi": (28.62248, 77.21457),
    "hyderabad": (17.38923, 78.48036),
    "mumbai": (19.05897, 72.87822),
    "pune": (18.51159, 73.87447),
}


def get_road_distance_multiplier() -> float:
    try:
        return max(1.0, float(os.getenv("ROAD_DISTANCE_MULTIPLIER", "1.35")))
    except ValueError:
        return 1.35


def get_delivery_speed_kmph() -> float:
    try:
        return max(5.0, float(os.getenv("DELIVERY_SPEED_KMPH", "22.0")))
    except ValueError:
        return 22.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def city_center_coords(city: str | None) -> tuple[float | None, float | None]:
    if not city:
        return None, None
    coords = CITY_DEFAULT_COORDS.get(city.strip().lower())
    return coords if coords else (None, None)


def calculate_eta(
    prep_minutes: int,
    restaurant_lat: float | None = None,
    restaurant_lng: float | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> dict:
    """
    Calculate real distance-based ETA:
        ETA = preparation_time + ceil((haversine_km * road_multiplier / speed_kmph) * 60)

    If either restaurant or customer coordinates are unavailable, returns an
    explicit 'unavailable' status instead of fabricating a travel time.
    """
    prep = int(prep_minutes) if prep_minutes is not None else 0

    if (
        restaurant_lat is None
        or restaurant_lng is None
        or user_lat is None
        or user_lng is None
    ):
        return {
            "prep_minutes": prep,
            "travel_minutes": None,
            "estimated_delivery_minutes": None,
            "distance_km": None,
            "eta_status": "unavailable",
            "eta_note": "Add delivery coordinates (latitude & longitude) to calculate distance-based ETA.",
        }

    straight_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    road_km = straight_km * get_road_distance_multiplier()
    speed_kmph = get_delivery_speed_kmph()
    travel_minutes = max(3, math.ceil((road_km / speed_kmph) * 60.0))

    return {
        "prep_minutes": prep,
        "travel_minutes": travel_minutes,
        "estimated_delivery_minutes": prep + travel_minutes,
        "distance_km": round(road_km, 2),
        "eta_status": "computed",
        "eta_note": f"Estimated {road_km:.1f} km road distance at {speed_kmph:.0f} km/h.",
    }
