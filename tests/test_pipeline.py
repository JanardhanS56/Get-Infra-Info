import unittest
from unittest.mock import patch
from garuda.models import (
    PlaceInfo,
    RoadStats,
    CriticalInfrastructure,
    CivicAndEnvironment,
)
from garuda.analyzer import compute_urbanization_index, compute_infrastructure_score
from garuda.apis.overpass import fetch_building_and_road_counts
from garuda.apis.http_client import clear_cache
from garuda.engine import analyze_sector


class TestPipelineAndAnalysis(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_urbanization_index_calculation(self):
        rating, _ = compute_urbanization_index(1500.0, 350.0)
        self.assertIn("Hyper-Dense", rating)

        rural_rating, _ = compute_urbanization_index(5.0, 2.0)
        self.assertIn("Rural", rural_rating)

    def test_infrastructure_scoring_and_area_scaling(self):
        crit = CriticalInfrastructure(
            hospitals=6,
            clinics=12,
            pharmacies=20,
            police_stations=3,
            fire_stations=2,
            schools=20,
            colleges_universities=4,
            emergency_services_total=5,
            healthcare_total=38,
            education_total=24,
        )
        civic = CivicAndEnvironment(
            places_of_worship=15,
            banks_and_atms=15,
            fuel_charging_stations=8,
            water_bodies_ways=5,
            parks_and_green=8,
            supermarkets_markets=10,
        )
        roads = RoadStats(
            total_road_segments=4000,
            motorway_trunk=150,
            primary_secondary=500,
            tertiary_residential=2500,
            service_living_street=600,
            track_unclassified=250,
            pedestrian_cycleways=300,
            bridges=25,
            tunnels=4,
            railways=10,
            road_density_per_sq_km=40.0,
        )
        rating, score = compute_infrastructure_score(crit, civic, roads, area_sq_km=100.0)
        self.assertGreaterEqual(score, 70)
        self.assertIn("Tier-1", rating)

        # Quarter-size sector (25 km²) with 1/4th counts should score equally
        small_crit = CriticalInfrastructure(
            hospitals=2, clinics=3, pharmacies=5,
            police_stations=1, fire_stations=1,
            schools=5, colleges_universities=1,
        )
        small_civic = CivicAndEnvironment(
            banks_and_atms=4, fuel_charging_stations=1, supermarkets_markets=1,
        )
        small_roads = RoadStats(
            motorway_trunk=1, primary_secondary=3, railways=1, pedestrian_cycleways=3,
        )
        _, small_score = compute_infrastructure_score(small_crit, small_civic, small_roads, area_sq_km=25.0)
        self.assertEqual(small_score, 100)

    def test_overpass_fetches_buildings_and_roads(self):
        mock_response = {
            "elements": [
                {"type": "count", "tags": {"total": "1200"}},
                {"type": "count", "tags": {"total": "450"}},
                {"type": "count", "tags": {"total": "10"}},
                {"type": "count", "tags": {"total": "40"}},
                {"type": "count", "tags": {"total": "250"}},
                {"type": "count", "tags": {"total": "80"}},
                {"type": "count", "tags": {"total": "30"}},
                {"type": "count", "tags": {"total": "5"}},
            ]
        }
        with patch("garuda.apis.overpass.run_overpass_query", return_value=mock_response):
            res = fetch_building_and_road_counts(12.9, 77.5, 13.0, 77.6)
        self.assertIsNotNone(res)
        self.assertEqual(res["total_buildings"], 1200)
        self.assertEqual(res["total_roads"], 450)
        self.assertEqual(res["motorway_trunk"], 10)
        self.assertEqual(res["railways"], 5)

    def test_analyze_sector_progress_and_sources(self):
        events = []
        with patch("garuda.engine.fetch_place_info", return_value=PlaceInfo(display_name="Test City", city="Test", is_fallback=False)), \
             patch("garuda.engine.fetch_elevation_and_weather", return_value=(920.0, 26.5, "Clear sky")), \
             patch("garuda.engine.fetch_building_and_road_counts", return_value={
                 "total_buildings": 500, "total_roads": 200, "motorway_trunk": 5,
                 "primary_secondary": 20, "tertiary_residential": 120,
                 "service_living_street": 30, "pedestrian_cycleways": 15, "railways": 2,
             }), \
             patch("garuda.engine.fetch_amenities_and_infrastructure", return_value={
                 "hospitals": 2, "clinics": 3, "pharmacies": 5, "police_stations": 1,
                 "fire_stations": 1, "schools": 6, "colleges_universities": 1,
                 "banks_and_atms": 4, "fuel_charging_stations": 2,
                 "places_of_worship": 3, "supermarkets_markets": 3,
                 "water_bodies_ways": 2, "parks_and_green": 4,
             }):
            report = analyze_sector(12.9716, 77.5946, side_length_km=5.0, progress_callback=events.append)

        self.assertEqual(report.bbox.side_length_km, 5.0)
        self.assertEqual(report.bbox.area_sq_km, 25.0)
        self.assertEqual(report.roads.total_road_segments, 200)
        self.assertEqual(report.warnings, [])
        self.assertEqual(report.data_sources.get("overpass_counts"), "live")
        self.assertGreaterEqual(len(events), 6)


if __name__ == "__main__":
    unittest.main()
