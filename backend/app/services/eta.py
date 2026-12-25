
def calculate_travel_time(restaurant_id: str) -> int:
    """
    Simulated travel time.
    Produces a consistent estimate for each restaurant.
    Replace with real routing later.
    """

    numeric_id = int(restaurant_id[1:])

    # Simulated travel time between 12 and 30 minutes
    travel_minutes = 12 + (numeric_id * 7 % 19)

    return travel_minutes


def calculate_eta(prep_minutes: int, restaurant_id: str) -> dict:
    travel_minutes = calculate_travel_time(restaurant_id)

    total_eta = prep_minutes + travel_minutes

    return {
        "prep_minutes": prep_minutes,
        "travel_minutes": travel_minutes,
        "estimated_delivery_minutes": total_eta
    }
