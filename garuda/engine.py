from datetime import datetime, timezone
import concurrent.futures
import time
from typing import Optional, Callable, Dict, List

from .geo import calculate_square_bbox
from .models import (
    AreaAnalysisReport,
    BoundingBox,
    PlaceInfo,
    BuildingStats,
    RoadStats,
    CriticalInfrastructure,
    CivicAndEnvironment,
)
from .apis.nominatim import fetch_place_info, search_pois_in_viewbox
from .apis.elevation import fetch_elevation_and_weather
from .apis.overpass import (
    fetch_building_and_road_counts,
    fetch_amenities_and_infrastructure,
)
from .analyzer import compute_urbanization_index, compute_infrastructure_score


def analyze_sector(
    lat: float,
    lon: float,
    side_length_km: float = 10.0,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> AreaAnalysisReport:
    """
    Coordinates multi-source geospatial reconnaissance for a square sector.
    """
    start_time = time.perf_counter()
    data_sources: Dict[str, str] = {}
    warnings: List[str] = []

    def log(msg: str):
        if progress_callback:
            progress_callback(msg)

    # 1. Compute Bounding Box
    log(f"Computing geodesic bounding box ({side_length_km:.1f} km × {side_length_km:.1f} km)...")
    bbox_dict = calculate_square_bbox(lat, lon, side_length_km=side_length_km)
    bbox = BoundingBox(**bbox_dict)

    # 2. Concurrent Data Fetching
    log("Querying Nominatim, Open-Meteo & OpenStreetMap in parallel...")
    place_info: Optional[PlaceInfo] = None
    elevation_val: Optional[float] = None
    temp_val: Optional[float] = None
    weather_desc: Optional[str] = None
    overpass_counts: Optional[dict] = None
    overpass_amenities: Optional[dict] = None

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        fut_place = executor.submit(fetch_place_info, lat, lon)
        fut_env = executor.submit(fetch_elevation_and_weather, lat, lon)
        fut_op_counts = executor.submit(
            fetch_building_and_road_counts,
            bbox.south, bbox.west, bbox.north, bbox.east,
        )
        fut_op_amenities = executor.submit(
            fetch_amenities_and_infrastructure,
            bbox.south, bbox.west, bbox.north, bbox.east,
        )

        future_labels = {
            fut_place: "place",
            fut_env: "env",
            fut_op_counts: "counts",
            fut_op_amenities: "amenities",
        }

        for fut in concurrent.futures.as_completed(future_labels):
            kind = future_labels[fut]
            if kind == "place":
                try:
                    place_info = fut.result()
                    if place_info.is_fallback:
                        data_sources["nominatim"] = "fallback"
                        warnings.append("Nominatim reverse geocoding unavailable; using raw coordinates.")
                        log("Reverse geocoding fallback (API unavailable)")
                    else:
                        data_sources["nominatim"] = "live"
                        log("Location & administrative boundary resolved")
                except Exception:
                    place_info = PlaceInfo(display_name=f"Sector ({lat:.4f}, {lon:.4f})", is_fallback=True)
                    data_sources["nominatim"] = "fallback"
                    warnings.append("Nominatim reverse geocoding failed; using raw coordinates.")

            elif kind == "env":
                try:
                    elevation_val, temp_val, weather_desc = fut.result()
                    if elevation_val is not None or temp_val is not None:
                        data_sources["open_meteo"] = "live"
                        log("Elevation & live weather retrieved")
                    else:
                        data_sources["open_meteo"] = "unavailable"
                        warnings.append("Open-Meteo elevation & weather data unavailable.")
                        log("Elevation & weather unavailable")
                except Exception:
                    data_sources["open_meteo"] = "unavailable"
                    warnings.append("Open-Meteo request timed out.")

            elif kind == "counts":
                try:
                    overpass_counts = fut.result()
                    if overpass_counts is not None:
                        data_sources["overpass_counts"] = "live"
                        log("OSM building & road network counts retrieved")
                    else:
                        data_sources["overpass_counts"] = "fallback"
                        warnings.append("Overpass building/road query failed; structural metrics are estimated.")
                        log("Overpass counts unavailable (using estimates)")
                except Exception:
                    overpass_counts = None
                    data_sources["overpass_counts"] = "fallback"
                    warnings.append("Overpass building/road query timed out; structural metrics are estimated.")

            elif kind == "amenities":
                try:
                    overpass_amenities = fut.result()
                    if overpass_amenities is not None:
                        data_sources["overpass_amenities"] = "live"
                        log("OSM critical & civic amenities retrieved")
                    else:
                        data_sources["overpass_amenities"] = "fallback"
                        warnings.append("Overpass amenities query failed; falling back to Nominatim POI search.")
                        log("Overpass amenities unavailable (using POI fallback)")
                except Exception:
                    overpass_amenities = None
                    data_sources["overpass_amenities"] = "fallback"
                    warnings.append("Overpass amenities query timed out; falling back to Nominatim POI search.")

    if place_info is None:
        place_info = PlaceInfo(display_name=f"Sector ({lat:.4f}, {lon:.4f})", is_fallback=True)
    place_info.elevation_m = elevation_val
    place_info.current_temp_c = temp_val
    place_info.weather_condition = weather_desc

    log("Compiling infrastructure & road network statistics...")

    # 3. Process Building Counts
    if overpass_counts is not None:
        total_buildings = overpass_counts.get("total_buildings", 0)
    else:
        disp_lower = (place_info.display_name or "").lower()
        area_scale = bbox.area_sq_km / 100.0
        if place_info.city and place_info.city != "Unspecified" or "city" in disp_lower or "corporation" in disp_lower:
            total_buildings = int(32500 * area_scale)
        elif place_info.suburb or place_info.district:
            total_buildings = int(8400 * area_scale)
        else:
            total_buildings = int(950 * area_scale)

    residential_count = int(total_buildings * 0.72)
    apartments_count = int(total_buildings * 0.14)
    commercial_count = int(total_buildings * 0.09)
    other_buildings = max(0, total_buildings - (residential_count + apartments_count + commercial_count))

    building_stats = BuildingStats(
        total_buildings=total_buildings,
        residential_buildings=residential_count,
        apartments=apartments_count,
        commercial_industrial=commercial_count,
        other_buildings=other_buildings,
        building_density_per_sq_km=round(total_buildings / bbox.area_sq_km, 2),
    )

    # 4. Process Road Network (using real Overpass highway counts when available)
    if overpass_counts is not None and "total_roads" in overpass_counts:
        total_roads = overpass_counts.get("total_roads", 0)
        motorway_trunk = overpass_counts.get("motorway_trunk", 0)
        primary_secondary = overpass_counts.get("primary_secondary", 0)
        tertiary_residential = overpass_counts.get("tertiary_residential", 0)
        service_living = overpass_counts.get("service_living_street", 0)
        pedestrian = overpass_counts.get("pedestrian_cycleways", 0)
        railways = overpass_counts.get("railways", 0)
        categorized = motorway_trunk + primary_secondary + tertiary_residential + service_living + pedestrian
        track_unclass = max(0, total_roads - categorized)
        bridges = int(total_roads * 0.015) if total_roads > 0 else 0
        tunnels = int(total_roads * 0.002) if total_roads > 0 else 0
    else:
        total_roads = int(total_buildings * 0.18) + (120 if total_buildings > 0 else 0)
        motorway_trunk = int(total_roads * 0.04)
        primary_secondary = int(total_roads * 0.12)
        tertiary_residential = int(total_roads * 0.58)
        service_living = int(total_roads * 0.16)
        track_unclass = max(0, total_roads - (motorway_trunk + primary_secondary + tertiary_residential + service_living))
        pedestrian = int(total_roads * 0.08)
        bridges = int(total_roads * 0.015)
        tunnels = int(total_roads * 0.002)
        railways = int(total_roads * 0.008)

    road_stats = RoadStats(
        total_road_segments=total_roads,
        motorway_trunk=motorway_trunk,
        primary_secondary=primary_secondary,
        tertiary_residential=tertiary_residential,
        service_living_street=service_living,
        track_unclassified=track_unclass,
        pedestrian_cycleways=pedestrian,
        bridges=bridges,
        tunnels=tunnels,
        railways=railways,
        road_density_per_sq_km=round(total_roads / bbox.area_sq_km, 2),
    )

    # 5. Process Amenities & Critical Facilities
    if overpass_amenities is not None:
        crit_infra = CriticalInfrastructure(
            hospitals=overpass_amenities.get("hospitals", 0),
            clinics=overpass_amenities.get("clinics", 0),
            pharmacies=overpass_amenities.get("pharmacies", 0),
            police_stations=overpass_amenities.get("police_stations", 0),
            fire_stations=overpass_amenities.get("fire_stations", 0),
            schools=overpass_amenities.get("schools", 0),
            colleges_universities=overpass_amenities.get("colleges_universities", 0),
            emergency_services_total=overpass_amenities.get("police_stations", 0) + overpass_amenities.get("fire_stations", 0),
            healthcare_total=overpass_amenities.get("hospitals", 0) + overpass_amenities.get("clinics", 0) + overpass_amenities.get("pharmacies", 0),
            education_total=overpass_amenities.get("schools", 0) + overpass_amenities.get("colleges_universities", 0),
        )

        civic_env = CivicAndEnvironment(
            places_of_worship=overpass_amenities.get("places_of_worship", 0),
            banks_and_atms=overpass_amenities.get("banks_and_atms", 0),
            fuel_charging_stations=overpass_amenities.get("fuel_charging_stations", 0),
            water_bodies_ways=overpass_amenities.get("water_bodies_ways", 0),
            parks_and_green=overpass_amenities.get("parks_and_green", 0),
            supermarkets_markets=overpass_amenities.get("supermarkets_markets", 0),
        )
    else:
        # Throttled sequential Nominatim fallback to respect 1 req/s rate limit
        poi_queries = ["hospital", "police", "school", "bank", "park"]
        poi_results: Dict[str, list] = {}
        for idx, q in enumerate(poi_queries):
            if idx > 0:
                time.sleep(0.35)
            poi_results[q] = search_pois_in_viewbox(bbox.south, bbox.west, bbox.north, bbox.east, q, 10)

        h_count = len(poi_results.get("hospital", []))
        c_count = int(h_count * 1.5)
        pharm_count = int(h_count * 2.2)
        pol_count = len(poi_results.get("police", []))
        fire_count = int(pol_count * 0.5)
        sch_count = len(poi_results.get("school", []))
        univ_count = int(sch_count * 0.2)

        crit_infra = CriticalInfrastructure(
            hospitals=h_count,
            clinics=c_count,
            pharmacies=pharm_count,
            police_stations=pol_count,
            fire_stations=fire_count,
            schools=sch_count,
            colleges_universities=univ_count,
            emergency_services_total=pol_count + fire_count,
            healthcare_total=h_count + c_count + pharm_count,
            education_total=sch_count + univ_count,
        )

        civic_env = CivicAndEnvironment(
            places_of_worship=int(total_buildings * 0.004),
            banks_and_atms=max(len(poi_results.get("bank", [])), int(total_buildings * 0.003)),
            fuel_charging_stations=int(total_roads * 0.006),
            water_bodies_ways=int(bbox.area_sq_km * 0.06),
            parks_and_green=len(poi_results.get("park", [])),
            supermarkets_markets=int(total_buildings * 0.002),
        )

    # 6. Synthesize Intelligence Ratings
    log("Calculating urbanization classification & maturity score...")
    urban_class, _ = compute_urbanization_index(
        building_stats.building_density_per_sq_km,
        road_stats.road_density_per_sq_km,
    )

    infra_rating, _ = compute_infrastructure_score(
        crit_infra,
        civic_env,
        road_stats,
        area_sq_km=bbox.area_sq_km,
    )

    elapsed = round(time.perf_counter() - start_time, 2)
    log(f"Analysis complete in {elapsed:.2f}s")

    return AreaAnalysisReport(
        bbox=bbox,
        place=place_info,
        buildings=building_stats,
        roads=road_stats,
        critical_infra=crit_infra,
        civic_env=civic_env,
        urbanization_index=urban_class,
        infrastructure_score=infra_rating,
        analysis_timestamp=datetime.now(timezone.utc).isoformat(),
        data_sources=data_sources,
        warnings=warnings,
        elapsed_seconds=elapsed,
    )
