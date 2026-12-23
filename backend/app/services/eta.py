import math

CITY_CENTRES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.96801, 77.58710),
    "Chennai": (13.06893, 80.27467),
    "Delhi": (28.62248, 77.21457),
    "Hyderabad": (17.38923, 78.48036),
    "Mumbai": (19.05897, 72.87822),
    "Pune": (18.51159, 73.87447),
}

TRAVEL_SPEED_KMH = 20.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius_km * c


def resolve_user_coordinates(city: str, lat: float | None, lng: float | None) -> tuple[float, float]:
    if lat is not None and lng is not None:
        return lat, lng
    return CITY_CENTRES.get(city, CITY_CENTRES["Bengaluru"])


def calculate_eta_minutes(
    prep_minutes: list[int] | int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_city: str,
    user_lat: float | None,
    user_lng: float | None,
) -> int:
    if isinstance(prep_minutes, int):
        max_prep = prep_minutes
    else:
        max_prep = max(prep_minutes) if prep_minutes else 0
    u_lat, u_lng = resolve_user_coordinates(user_city, user_lat, user_lng)
    distance_km = haversine_km(restaurant_lat, restaurant_lng, u_lat, u_lng)
    travel_minutes = (distance_km / TRAVEL_SPEED_KMH) * 60.0
    return int(round(max_prep + travel_minutes))

