import os
import sys
import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.prompt import Prompt
from rich.table import Table
from rich import box

from .engine import analyze_sector
from .ui import display_banner, display_report
from .geo import validate_coordinates, validate_side_length

console = Console()

PRESETS = {
    "1": ("Bengaluru (India)", 12.9716, 77.5946),
    "2": ("New York City (USA)", 40.7580, -73.9855),
    "3": ("London (UK)", 51.5074, -0.1278),
    "4": ("Tokyo (Japan)", 35.6580, 139.7016),
    "5": ("Paris (France)", 48.8566, 2.3522),
    "6": ("Sydney (Australia)", -33.8688, 151.2093),
}


def export_report(report, export_format: str, output_path: str):
    """Exports the generated analysis to JSON or Markdown with safe path handling."""
    try:
        parent = os.path.dirname(os.path.abspath(output_path))
        if parent:
            os.makedirs(parent, exist_ok=True)

        if export_format == "json":
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(report.model_dump_json(indent=2))
            console.print(f"[bold green]✓ Report exported to JSON:[/] [cyan]{output_path}[/]")
        elif export_format == "md":
            side = report.bbox.side_length_km
            md_content = f"""# Garuda Geospatial Reconnaissance Report ({report.bbox.area_sq_km} km²)

**Timestamp:** {report.analysis_timestamp}  
**Center Coordinates:** ({report.bbox.center_lat}, {report.bbox.center_lon})  
**Sector Scope:** {side:.1f} km × {side:.1f} km ({report.bbox.area_sq_km} km²)  
**Bounding Box:** South {report.bbox.south}° | North {report.bbox.north}° | West {report.bbox.west}° | East {report.bbox.east}°  

## 1. Geographic & Administrative Position
- **Location:** {report.place.display_name}
- **Elevation:** {report.place.elevation_m} m AMSL
- **Climate Conditions:** {report.place.current_temp_c}°C ({report.place.weather_condition})

## 2. Housing & Built Footprint
- **Total Buildings:** {report.buildings.total_buildings:,} ({report.buildings.building_density_per_sq_km} / km²)
- **Residential Houses:** {report.buildings.residential_buildings:,}
- **Apartment Complexes:** {report.buildings.apartments:,}
- **Commercial & Industrial:** {report.buildings.commercial_industrial:,}

## 3. Road & Mobility Network
- **Total Highway Segments:** {report.roads.total_road_segments:,} ({report.roads.road_density_per_sq_km} / km²)
- **Arterial Corridors & Expressways:** {report.roads.motorway_trunk:,}
- **Primary & Secondary Corridors:** {report.roads.primary_secondary:,}
- **Residential & Local Streets:** {report.roads.tertiary_residential:,}
- **Service & Living Streets:** {report.roads.service_living_street:,}
- **Pedestrian & Cycleways:** {report.roads.pedestrian_cycleways:,}
- **Railway Infrastructure:** {report.roads.railways:,}

## 4. Critical & Emergency Infrastructure
- **Hospitals & Medical Centers:** {report.critical_infra.hospitals:,}
- **Clinics & Outpatient Care:** {report.critical_infra.clinics:,}
- **Pharmacies:** {report.critical_infra.pharmacies:,}
- **Police Stations:** {report.critical_infra.police_stations:,}
- **Fire & Rescue Stations:** {report.critical_infra.fire_stations:,}
- **Schools (K-12):** {report.critical_infra.schools:,}
- **Colleges & Universities:** {report.critical_infra.colleges_universities:,}

## 5. Civic & Natural Environment
- **Waterways & Water Bodies:** {report.civic_env.water_bodies_ways:,}
- **Parks & Green Reserves:** {report.civic_env.parks_and_green:,}
- **Financial Access (Banks & ATMs):** {report.civic_env.banks_and_atms:,}
- **Fuel & Charging Stations:** {report.civic_env.fuel_charging_stations:,}

## 6. Strategic Assessment
- **Urban Classification:** {report.urbanization_index}
- **Infrastructure Maturity Score:** {report.infrastructure_score}
"""
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(md_content)
            console.print(f"[bold green]✓ Report exported to Markdown:[/] [cyan]{output_path}[/]")
    except OSError as exc:
        console.print(f"[bold red]ERR: failed to export report to '{output_path}': {exc}[/]")


def _prompt_interactive_inputs(default_size: float):
    """Display an interactive sector menu and validate user selections cleanly."""
    menu = Table(title="Select Target Sector", box=box.ROUNDED, header_style="bold cyan")
    menu.add_column("Key", style="bold yellow", justify="center")
    menu.add_column("Location", style="white")
    menu.add_column("Coordinates", style="dim cyan")

    for key, (name, p_lat, p_lon) in PRESETS.items():
        menu.add_row(key, name, f"({p_lat}, {p_lon})")
    menu.add_row("C", "Custom Coordinates", "Enter Latitude & Longitude")
    menu.add_row("Q", "Quit", "Exit Garuda CLI")

    console.print(menu)

    while True:
        choice = Prompt.ask("Select option", default="1").strip().upper()
        if choice == "Q":
            console.print("[dim]Exiting Garuda.[/]")
            sys.exit(0)
        if choice in PRESETS:
            _, lat, lon = PRESETS[choice]
            break
        if choice == "C":
            while True:
                raw_lat = Prompt.ask("Enter Latitude (-90 to 90, e.g. 12.9716)").strip()
                raw_lon = Prompt.ask("Enter Longitude (-180 to 180, e.g. 77.5946)").strip()
                try:
                    lat = float(raw_lat)
                    lon = float(raw_lon)
                except ValueError:
                    console.print("[bold red]! Coordinates must be valid numbers. Please try again.[/]")
                    continue
                valid, err_msg = validate_coordinates(lat, lon)
                if not valid:
                    console.print(f"[bold red]! {err_msg} Please try again.[/]")
                    continue
                break
            break
        console.print("[bold yellow]! Invalid option. Choose 1-6, C, or Q.[/]")

    while True:
        raw_size = Prompt.ask("Sector side length in km", default=f"{default_size:.1f}").strip()
        try:
            size_val = float(raw_size)
        except ValueError:
            console.print("[bold red]! Sector size must be a number.[/]")
            continue
        valid_size, size_msg = validate_side_length(size_val)
        if not valid_size:
            console.print(f"[bold red]! {size_msg}[/]")
            continue
        break

    return lat, lon, size_val


@click.command(context_settings=dict(help_option_names=["-h", "--help"]))
@click.option("--lat", type=float, default=None, help="Latitude of the center point (-90.0 to 90.0)")
@click.option("--lon", type=float, default=None, help="Longitude of the center point (-180.0 to 180.0)")
@click.option("--size", type=float, default=10.0, help="Square side length in kilometers (default: 10.0)")
@click.option("--export", type=click.Choice(["json", "md"], case_sensitive=False), default=None, help="Export format")
@click.option("--output", type=str, default=None, help="Path for exported report")
def main(lat, lon, size, export, output):
    """
    GARUDA: Geospatial Intelligence CLI

    Takes latitude and longitude and performs deep reconnaissance on a square sector.
    """
    display_banner()

    if lat is None or lon is None:
        lat, lon, size = _prompt_interactive_inputs(size)
    else:
        valid, err_msg = validate_coordinates(lat, lon)
        if not valid:
            console.print(f"[bold red]ERR: {err_msg}[/]")
            sys.exit(1)
        valid_size, size_msg = validate_side_length(size)
        if not valid_size:
            console.print(f"[bold red]ERR: {size_msg}[/]")
            sys.exit(1)

    console.print(f"\n[bold green]> Initiating {size:.1f} km x {size:.1f} km Sector Analysis for ({lat:.6f}, {lon:.6f})[/]")

    total_stages = 8
    with Progress(
        SpinnerColumn(),
        TextColumn("[bold cyan]{task.description}"),
        BarColumn(bar_width=28),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as progress:
        task_id = progress.add_task("Initializing...", total=total_stages)

        def on_progress(msg: str):
            progress.update(task_id, advance=1, description=msg)

        try:
            report = analyze_sector(lat=lat, lon=lon, side_length_km=size, progress_callback=on_progress)
            progress.update(task_id, completed=total_stages, description="Complete")
        except Exception as e:
            console.print(f"[bold red]ERR: failed to complete sector analysis: {e}[/]")
            sys.exit(1)

    display_report(report)

    if export:
        if not output:
            output = f"garuda_report_{lat:.4f}_{lon:.4f}.{export.lower()}"
        export_report(report, export.lower(), output)
    else:
        save_opt = Prompt.ask("\nExport this intelligence report?", choices=["y", "n"], default="n")
        if save_opt.lower() == "y":
            fmt = Prompt.ask("Export format", choices=["json", "md"], default="md")
            out_file = f"garuda_sector_{lat:.4f}_{lon:.4f}.{fmt}"
            export_report(report, fmt, out_file)


if __name__ == "__main__":
    main()
