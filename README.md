# Garuda: Geospatial Sector Reconnaissance CLI

A fast, terminal-based geospatial intelligence tool that accepts geographic coordinates (**Latitude** & **Longitude**), computes a geodesic square bounding box (default **10 km × 10 km / 100 km²**, customizable via `--size`), and aggregates infrastructure, mobility, emergency, civic, and environmental metrics from free public APIs.

---

## Screenshots

### Interactive Sector Menu
![Garuda Interactive Menu](docs/images/cli_menu.svg)

### Live Reconnaissance Report
![Garuda Sector Report](docs/images/cli_report.svg)

---

## Core Capabilities

- **Precision Geodesic Bounding Box**: Computes a square sector centered on `(lat, lon)` with strict validation (`NaN`, `Inf`, `bool`, size bounds, and antimeridian clamping).
- **Live OpenStreetMap Building & Road Counts**: Queries Overpass `out count;` across 4 raced mirrors for buildings, total highway segments, expressways/trunks, primary/secondary roads, residential streets, service roads, pedestrian/cycleways, and railways.
- **Critical & Emergency Infrastructure**: Hospitals, clinics, pharmacies, police stations, fire stations, K-12 schools, and colleges/universities.
- **Civic Amenities & Environment**: Waterways/water bodies, parks/green cover, banks/ATMs, fuel/EV charging stations, places of worship, and supermarkets/markets.
- **Elevation & Live Weather**: Concurrent Open-Meteo elevation (AMSL) and current temperature/weather conditions.
- **Interactive Terminal & Live Loading Screen**: Rich interactive preset/custom/quit menu, multi-stage `Progress` loading bar, and a `DATA SOURCES & NOTIFICATIONS` panel clearly indicating `LIVE` vs `FALLBACK` / `UNAVAILABLE` APIs.
- **Zero API Keys Required**: Uses public OpenStreetMap Overpass, Nominatim, and Open-Meteo APIs with connection pooling and in-memory TTL caching.

---

## Installation

Python 3.9+ is required.

```bash
git clone https://github.com/JanardhanS56/Get-Infra-Info.git
cd Get-Infra-Info
pip install -r requirements.txt
```

Dependencies:
- `requests` (HTTP connection pooling, retries, API requests)
- `rich` (Terminal tables, panels, progress bars, interactive prompts)
- `pydantic` (Validated geospatial data models)
- `click` (CLI argument parsing)

---

## Usage

### 1. Interactive Terminal Mode
Run without arguments to open the interactive sector menu (presets, custom coordinates, and sector size):

```bash
python garuda_app.py
# or
python -m garuda
```

### 2. Direct CLI Arguments
Provide coordinates via `--lat` and `--lon` (and optional `--size` in km):

```bash
# Bengaluru Center (default 10 km x 10 km)
python garuda_app.py --lat 12.9716 --lon 77.5946

# Manhattan, New York City (5 km x 5 km)
python garuda_app.py --lat 40.7580 --lon -73.9855 --size 5.0

# London Center
python garuda_app.py --lat 51.5074 --lon -0.1278
```

### 3. Exporting Reports
Export the generated intelligence directly to JSON or Markdown:

```bash
python garuda_app.py --lat 12.9716 --lon 77.5946 --export md --output bengaluru_report.md
python garuda_app.py --lat 40.7580 --lon -73.9855 --export json --output nyc_sector.json
```

---

## Architecture & Design

### Data Flow

```mermaid
flowchart LR
    CLI["cli.py (Click + Rich Progress)"] --> GEO["geo.py (BBox & Validation)"]
    GEO --> ENG["engine.py (ThreadPool Coordinator)"]
    ENG --> NOM["apis/nominatim.py (Reverse Geocode & POI Fallback)"]
    ENG --> MET["apis/elevation.py (Concurrent Elevation & Weather)"]
    ENG --> OVP["apis/overpass.py (4-Mirror Race: Buildings, Roads, Amenities)"]
    NOM & MET --> HTTP["apis/http_client.py (Session Pool + TTL Cache)"]
    OVP --> HTTP
    ENG --> ANA["analyzer.py (Area-Normalized Scoring & Urban Index)"]
    ANA --> MOD["models.py (Pydantic Report + Source Status)"]
    MOD --> UI["ui.py (Rich Panels, Tables & Notifications)"]
```

### Key Design Decisions

1. **Overpass Mirror Racing (`garuda/apis/overpass.py`)**: Instead of sequential mirror retries that can stall for 40–50s when one public Overpass instance is overloaded, `run_overpass_query` races 4 public mirrors concurrently and returns the first `200 OK` JSON response.
2. **Single-Batch `out count;` Road & Building Query**: Building totals, total highways, 5 highway tiers, and railway counts are fetched in a single Overpass QL batch, avoiding multi-megabyte geometry downloads.
3. **Concurrent Environment Fetching (`garuda/apis/elevation.py`)**: Elevation and current weather are queried in parallel inside a shared `ThreadPoolExecutor` and cached for 180s.
4. **Transparent Fallbacks (`garuda/engine.py`, `garuda/ui.py`)**: If Overpass fails or times out, Garuda falls back to throttled Nominatim POI queries (respecting Nominatim's rate limit) and explicitly surfaces `FALLBACK` / `UNAVAILABLE` warnings in the `DATA SOURCES & NOTIFICATIONS` panel.
5. **Area-Normalized Scoring (`garuda/analyzer.py`)**: `compute_infrastructure_score` normalizes facility and road counts to a `100 km²` baseline (`scale = 100.0 / area_sq_km`) so custom `--size` sectors are scored fairly.

### Project Layout

```text
Get-Infra-Info/
├── garuda_app.py              # Root CLI entrypoint
├── requirements.txt           # Python dependencies
├── CONTRIBUTING.md            # Contribution workflow & guidelines
├── SECURITY.md                # Security policy & privacy guarantees
├── LICENSE                    # MIT License
├── docs/
│   └── images/                # Terminal screenshots (SVG)
├── garuda/
│   ├── __init__.py
│   ├── __main__.py            # `python -m garuda` entrypoint
│   ├── cli.py                 # Click CLI, interactive menu & Rich progress bar
│   ├── engine.py              # Concurrent reconnaissance coordinator
│   ├── geo.py                 # Geodesic bounding box & input validation
│   ├── analyzer.py            # Urbanization index & area-normalized scoring
│   ├── models.py              # Pydantic schemas & data source status
│   ├── ui.py                  # Rich terminal layout & notifications
│   └── apis/
│       ├── __init__.py
│       ├── http_client.py     # Shared requests.Session pool & TTL cache
│       ├── overpass.py        # 4-mirror Overpass QL client
│       ├── nominatim.py       # Nominatim reverse geocoding & POI search
│       └── elevation.py       # Concurrent Open-Meteo elevation & weather
└── tests/
    ├── test_geo.py            # Coordinate, size & antimeridian validation tests
    └── test_pipeline.py       # Overpass parsing, scoring & engine tests
```

---

## Testing

Run the unit test suite (offline, mocked APIs):

```bash
python -m unittest discover tests -v
```

---

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, testing requirements, and pull request guidelines.

## Security

See [SECURITY.md](SECURITY.md) for vulnerability reporting and privacy/security design details.

## License

Licensed under the [MIT License](LICENSE).
