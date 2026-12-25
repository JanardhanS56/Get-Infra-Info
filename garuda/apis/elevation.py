import concurrent.futures
from typing import Tuple, Optional
from .http_client import get_session, get_cached, set_cached

WEATHER_CODE_MAP = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def _fetch_elevation(lat: float, lon: float, timeout: int) -> Optional[float]:
    try:
        r = get_session().get(
            "https://api.open-meteo.com/v1/elevation",
            params={"latitude": lat, "longitude": lon},
            timeout=timeout,
        )
        if r.status_code == 200:
            elevations = r.json().get("elevation", [])
            if elevations:
                return round(float(elevations[0]), 1)
    except Exception:
        pass
    return None


def _fetch_weather(lat: float, lon: float, timeout: int) -> Tuple[Optional[float], Optional[str]]:
    try:
        r = get_session().get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current": "temperature_2m,weather_code"},
            timeout=timeout,
        )
        if r.status_code == 200:
            current = r.json().get("current", {})
            temp = current.get("temperature_2m")
            wcode = current.get("weather_code")
            return temp, WEATHER_CODE_MAP.get(wcode, "Unknown conditions")
    except Exception:
        pass
    return None, None


def fetch_elevation_and_weather(lat: float, lon: float, timeout: int = 6) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """
    Concurrently fetches elevation (meters above sea level) and current weather
    from the Open-Meteo public API.
    """
    cache_key = f"meteo:{lat:.4f},{lon:.4f}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        fut_elev = executor.submit(_fetch_elevation, lat, lon, timeout)
        fut_weather = executor.submit(_fetch_weather, lat, lon, timeout)
        elevation_m = fut_elev.result()
        temperature_c, weather_desc = fut_weather.result()

    result = (elevation_m, temperature_c, weather_desc)
    if elevation_m is not None or temperature_c is not None:
        set_cached(cache_key, result, ttl=180.0)
    return result
