import sys
from datetime import date

import click

from mountains import MOUNTAINS
from db import init_db, get_mountain_id, has_data, insert_observations
from api import fetch_historical


@click.command()
@click.option("--mountain", "-m", default=None, metavar="NAME",
              help="Mountain name (must match registry; see --list-mountains).")
@click.option("--start", "-s", default=None, metavar="YYYY-MM-DD",
              help="Start date (inclusive).")
@click.option("--end", "-e", default=None, metavar="YYYY-MM-DD",
              help="End date (inclusive).")
@click.option("--list-mountains", "list_mountains", is_flag=True, default=False,
              help="Print available mountains and exit.")
@click.option("--db", "db_path", default="wxdata.db", show_default=True, metavar="PATH",
              help="Path to the SQLite database file.")
def cli(mountain: str, start: str, end: str, list_mountains: bool, db_path: str) -> None:
    """Fetch historical hourly mountain weather and store it in a local SQLite database.

    Data is sourced from the Open-Meteo Archive API (ERA5 reanalysis, free, no key required).
    Already-fetched date ranges are skipped automatically.

    \b
    Examples:
      python fetch.py --list-mountains
      python fetch.py -m "Mount Rainier" -s 2024-01-01 -e 2024-01-31
      python fetch.py -m "Pikes Peak"    -s 2023-06-01 -e 2023-08-31 --db ~/weather.db
    """
    conn = init_db(db_path)

    if list_mountains:
        click.echo("Available mountains:\n")
        for name in sorted(MOUNTAINS):
            info = MOUNTAINS[name]
            click.echo(
                f"  {name:<22}  lat={info['lat']:>9.4f}  "
                f"lon={info['lon']:>10.4f}  elev={info['elevation_m']:.0f} m"
            )
        conn.close()
        return

    # Require all three fetch arguments
    missing = [flag for flag, val in [("--mountain", mountain), ("--start", start), ("--end", end)] if not val]
    if missing:
        click.echo(
            f"Error: {', '.join(missing)} required. "
            "Use --list-mountains to see available mountains.",
            err=True,
        )
        conn.close()
        sys.exit(1)

    # Validate mountain name
    if mountain not in MOUNTAINS:
        close_matches = [n for n in MOUNTAINS if mountain.lower() in n.lower()]
        hint = f"  Did you mean: {', '.join(close_matches)}?" if close_matches else ""
        click.echo(
            f"Error: '{mountain}' is not in the registry.{hint}\n"
            "Run --list-mountains to see all options.",
            err=True,
        )
        conn.close()
        sys.exit(1)

    # Validate dates
    try:
        start_d = date.fromisoformat(start)
        end_d = date.fromisoformat(end)
    except ValueError as exc:
        click.echo(f"Error: invalid date — {exc}", err=True)
        conn.close()
        sys.exit(1)

    if start_d > end_d:
        click.echo("Error: --start must be on or before --end.", err=True)
        conn.close()
        sys.exit(1)

    today = date.today()
    if end_d >= today:
        click.echo(
            f"Error: --end must be before today ({today}). "
            "Use the Open-Meteo forecast API for recent/future data.",
            err=True,
        )
        conn.close()
        sys.exit(1)

    mountain_id = get_mountain_id(conn, mountain)
    info = MOUNTAINS[mountain]

    if has_data(conn, mountain_id, start, end):
        days = (end_d - start_d).days + 1
        click.echo(
            f"Data already present for '{mountain}' {start} → {end} "
            f"({days} day{'s' if days != 1 else ''}). Skipping fetch."
        )
        conn.close()
        return

    click.echo(f"Fetching '{mountain}' {start} → {end} from Open-Meteo…")
    try:
        records = fetch_historical(info["lat"], info["lon"], info["elevation_m"], start, end)
    except Exception as exc:
        click.echo(f"Error fetching data: {exc}", err=True)
        conn.close()
        sys.exit(1)

    inserted = insert_observations(conn, mountain_id, mountain, records)
    skipped = len(records) - inserted
    click.echo(
        f"Done. {inserted} new rows inserted"
        + (f", {skipped} already existed." if skipped else ".")
    )
    conn.close()


if __name__ == "__main__":
    cli()
