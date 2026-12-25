from typing import Dict, Any, List
from ..models import PlaceInfo
from .http_client import get_session, get_cached, set_cached

USER_AGENT = "GarudaSpatialIntelligence/1.0 (terminal-app; contact: open-geo@garuda.local)"
NOMINATIM_BASE = "https://nominatim.openstreetmap.org"


def fetch_place_info(lat: float, lon: float, timeout: int = 8) -> PlaceInfo:
    """
    Reverse geocodes coordinates using OpenStreetMap Nominatim.
    Falls back gracefully if the API fails or is rate limited.
    """
    cache_key = f"nom_rev:{lat:.5f},{lon:.5f}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    params = {
        "format": "jsonv2",
        "lat": f"{lat:.6f}",
        "lon": f"{lon:.6f}",
        "zoom": 14,
        "addressdetails": 1,
    }

    try:
        resp = get_session().get(f"{NOMINATIM_BASE}/reverse", params=params, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            address = data.get("address", {})

            city = (
                address.get("city")
                or address.get("town")
                or address.get("village")
                or address.get("municipality")
            )
            suburb = address.get("suburb") or address.get("neighbourhood") or address.get("quarter")
            district = address.get("county") or address.get("district") or address.get("state_district")
            state = address.get("state") or address.get("province")
            country = address.get("country")
            country_code = address.get("country_code", "").upper() or None
            postcode = address.get("postcode")
            display_name = data.get("display_name", "Unknown Area")

            info = PlaceInfo(
                display_name=display_name,
                city=city,
                suburb=suburb,
                district=district,
                state=state,
                country=country,
                country_code=country_code,
                postcode=postcode,
                osm_type=data.get("osm_type"),
                is_fallback=False,
            )
            set_cached(cache_key, info)
            return info
    except Exception:
        pass

    return PlaceInfo(
        display_name=f"Coordinate Location ({lat:.4f}, {lon:.4f})",
        city="Unspecified",
        state="Unspecified",
        country="Unspecified",
        is_fallback=True,
    )


def search_pois_in_viewbox(
    south: float, west: float, north: float, east: float, query: str, limit: int = 10
) -> List[Dict[str, Any]]:
    """
    Searches for points of interest within the specified bounding box viewbox.
    viewbox format for Nominatim: left,top,right,bottom (i.e. west, north, east, south)
    """
    viewbox = f"{west:.6f},{north:.6f},{east:.6f},{south:.6f}"
    cache_key = f"nom_poi:{viewbox}:{query}:{limit}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    params = {
        "q": query,
        "format": "jsonv2",
        "bounded": 1,
        "viewbox": viewbox,
        "limit": limit,
    }
    try:
        resp = get_session().get(f"{NOMINATIM_BASE}/search", params=params, headers=headers, timeout=6)
        if resp.status_code == 200:
            data = resp.json()
            set_cached(cache_key, data)
            return data
    except Exception:
        pass
    return []
