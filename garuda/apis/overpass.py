import concurrent.futures
from typing import Dict, Any, Optional
import requests
from .http_client import get_cached, set_cached

OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

HEADERS = {
    "User-Agent": "GarudaSpatialIntelligence/1.0 (terminal-recon; dev@garuda.local)",
    "Accept": "application/json",
}


def _query_mirror(mirror: str, query: str, timeout: int) -> Optional[Dict[str, Any]]:
    try:
        resp = requests.post(
            mirror,
            data={"data": query},
            headers=HEADERS,
            timeout=(2.5, timeout),
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def run_overpass_query(query: str, timeout: int = 8) -> Optional[Dict[str, Any]]:
    """
    Races Overpass QL queries across available mirrors and returns the first valid response.
    """
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=len(OVERPASS_MIRRORS))
    try:
        futures = [executor.submit(_query_mirror, m, query, timeout) for m in OVERPASS_MIRRORS]
        for fut in concurrent.futures.as_completed(futures, timeout=timeout + 3):
            res = fut.result()
            if res is not None:
                return res
    except Exception:
        pass
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return None


def _extract_count(elements: list, index: int) -> int:
    """Safely extract an integer 'total' count from an Overpass count element."""
    if index >= len(elements):
        return 0
    try:
        return int(elements[index].get("tags", {}).get("total", 0))
    except (ValueError, TypeError):
        return 0


def fetch_building_and_road_counts(south: float, west: float, north: float, east: float) -> Optional[Dict[str, int]]:
    """
    Queries Overpass for building and highway tier counts in the bounding box.
    """
    bbox_str = f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"
    cache_key = f"op_counts:{bbox_str}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    combined_query = f"""[out:json][timeout:15];
(
  way["building"]({bbox_str});
  relation["building"]({bbox_str});
);
out count;
way["highway"]({bbox_str});
out count;
way["highway"~"^(motorway|motorway_link|trunk|trunk_link)$"]({bbox_str});
out count;
way["highway"~"^(primary|primary_link|secondary|secondary_link)$"]({bbox_str});
out count;
way["highway"~"^(tertiary|tertiary_link|residential|unclassified)$"]({bbox_str});
out count;
way["highway"~"^(service|living_street)$"]({bbox_str});
out count;
way["highway"~"^(pedestrian|footway|cycleway|path)$"]({bbox_str});
out count;
way["railway"]({bbox_str});
out count;
"""
    data = run_overpass_query(combined_query, timeout=12)
    if not data or "elements" not in data:
        return None

    elements = data["elements"]
    if not elements:
        return None

    results: Dict[str, int] = {
        "total_buildings": _extract_count(elements, 0),
        "total_roads": _extract_count(elements, 1),
        "motorway_trunk": _extract_count(elements, 2),
        "primary_secondary": _extract_count(elements, 3),
        "tertiary_residential": _extract_count(elements, 4),
        "service_living_street": _extract_count(elements, 5),
        "pedestrian_cycleways": _extract_count(elements, 6),
        "railways": _extract_count(elements, 7),
    }

    set_cached(cache_key, results)
    return results


def fetch_amenities_and_infrastructure(south: float, west: float, north: float, east: float) -> Optional[Dict[str, int]]:
    """
    Queries Overpass for tagged amenities, public facilities, and natural features.
    """
    bbox_str = f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"
    cache_key = f"op_amenities:{bbox_str}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    query = f"""[out:json][timeout:15];
(
  nwr["amenity"~"^(hospital|clinic|doctors|pharmacy|police|fire_station|school|college|university|bank|atm|place_of_worship|fuel|charging_station|marketplace)$"]({bbox_str});
  nwr["shop"="supermarket"]({bbox_str});
  nwr["waterway"]({bbox_str});
  nwr["natural"="water"]({bbox_str});
  nwr["leisure"~"^(park|garden)$"]({bbox_str});
);
out tags;
"""
    data = run_overpass_query(query, timeout=12)
    if not data or "elements" not in data:
        return None

    counts: Dict[str, int] = {
        "hospitals": 0,
        "clinics": 0,
        "pharmacies": 0,
        "police_stations": 0,
        "fire_stations": 0,
        "schools": 0,
        "colleges_universities": 0,
        "banks_and_atms": 0,
        "fuel_charging_stations": 0,
        "places_of_worship": 0,
        "supermarkets_markets": 0,
        "water_bodies_ways": 0,
        "parks_and_green": 0,
    }

    for el in data.get("elements", []):
        tags = el.get("tags", {})
        amenity = tags.get("amenity", "")
        natural = tags.get("natural", "")
        waterway = tags.get("waterway", "")
        leisure = tags.get("leisure", "")
        shop = tags.get("shop", "")

        if amenity == "hospital":
            counts["hospitals"] += 1
        elif amenity in ("clinic", "doctors"):
            counts["clinics"] += 1
        elif amenity == "pharmacy":
            counts["pharmacies"] += 1
        elif amenity == "police":
            counts["police_stations"] += 1
        elif amenity == "fire_station":
            counts["fire_stations"] += 1
        elif amenity == "school":
            counts["schools"] += 1
        elif amenity in ("college", "university"):
            counts["colleges_universities"] += 1
        elif amenity in ("bank", "atm"):
            counts["banks_and_atms"] += 1
        elif amenity in ("fuel", "charging_station"):
            counts["fuel_charging_stations"] += 1
        elif amenity == "place_of_worship":
            counts["places_of_worship"] += 1
        elif shop == "supermarket" or amenity == "marketplace":
            counts["supermarkets_markets"] += 1

        if waterway or natural == "water":
            counts["water_bodies_ways"] += 1
        if leisure in ("park", "garden"):
            counts["parks_and_green"] += 1

    set_cached(cache_key, counts)
    return counts
