# wxdata — Mountain Historical Weather

Fetches hourly historical weather for a fixed list of mountains and stores it in a local SQLite database. Data is sourced from the [Open-Meteo Archive API](https://open-meteo.com/en/docs/historical-weather-api) (ERA5 reanalysis, free, no API key required). Already-fetched date ranges are skipped automatically.

## Usage

```bash
# Install dependencies (once)
pip install -r requirements.txt

# List available mountains
python fetch.py --list-mountains

# Fetch a date range (re-running the same range is a no-op)
python fetch.py -m "Santanoni Peak" -s 2026-01-01 -e 2026-07-10

# Custom database path
python fetch.py -m "Santanoni Peak" -s 2026-01-01 -e 2026-07-10 --db ~/weather.db
```

## Querying the database

```bash
# Open the SQLite shell
sqlite3 wxdata.db

# All columns for a mountain, newest first
SELECT timestamp, temperature_c, windspeed_10m_kts, snowfall_cm, weather_description
  FROM observations
 WHERE mountain_name = 'Santanoni Peak'
 ORDER BY timestamp DESC
 LIMIT 20;

# Snow days only (WMO codes 71-77 = snow, 85-86 = snow showers)
SELECT timestamp, snowfall_cm, weather_description
  FROM observations
 WHERE mountain_name = 'Santanoni Peak'
   AND weather_code BETWEEN 71 AND 77
 ORDER BY timestamp;

# Daily max wind gust per month
SELECT strftime('%Y-%m', timestamp) AS month,
       MAX(windgusts_10m_kts)       AS max_gust_kts
  FROM observations
 WHERE mountain_name = 'Santanoni Peak'
 GROUP BY month
 ORDER BY month;
```
## HTML report

Generate a self-contained HTML page from the database — no web server required, opens directly in a browser. All data is embedded in the file; date filtering happens client-side.

```bash
# Generate report for a mountain (outputs <mountain-slug>.html)
python export_html.py -m "Santanoni Peak"

# Open immediately after generating
python export_html.py -m "Santanoni Peak" && open santanoni_peak.html

# Custom database path or output file
python export_html.py -m "Santanoni Peak" --db ~/weather.db --out ~/Desktop/wx.html


## Database schema

**`mountains`** — one row per mountain (seeded from `mountains.py`):

| Column | Type | Notes |
|--------|------|-------|
| id | INTEGER PK | |
| name | TEXT | unique |
| latitude | REAL | WGS84 |
| longitude | REAL | WGS84 |
| elevation_m | REAL | used for ERA5 downscaling |

**`observations`** — one row per mountain per hour:

| Column | Type | Notes |
|--------|------|-------|
| mountain_id | INTEGER FK | |
| mountain_name | TEXT | denormalized for easy querying |
| timestamp | TEXT | ISO8601 UTC, e.g. `2024-01-01T14:00` |
| temperature_c | REAL | air temp at 2 m, °C |
| windspeed_10m_kts | REAL | knots |
| winddirection_10m_deg | REAL | degrees (0 = N, 90 = E) |
| windgusts_10m_kts | REAL | knots |
| precipitation_mm | REAL | rain + snow combined, preceding hour |
| snowfall_cm | REAL | preceding hour |
| snow_depth_m | REAL | instantaneous |
| cloud_cover_pct | REAL | 0–100 % |
| weather_code | INTEGER | WMO code (see below) |
| weather_description | TEXT | human-readable label for the WMO code |

## Weather codes

`weather_code` and `weather_description` follow the **WMO Weather Interpretation Codes** standard used by Open-Meteo.
Full variable reference: <https://open-meteo.com/en/docs#weathervariables>

| Code | Description |
|------|-------------|
| 0 | Clear sky |
| 1 | Mainly clear |
| 2 | Partly cloudy |
| 3 | Overcast |
| 45 | Fog |
| 48 | Icy fog (depositing rime) |
| 51 | Light drizzle |
| 53 | Moderate drizzle |
| 55 | Dense drizzle |
| 56 | Light freezing drizzle |
| 57 | Heavy freezing drizzle |
| 61 | Slight rain |
| 63 | Moderate rain |
| 65 | Heavy rain |
| 66 | Light freezing rain |
| 67 | Heavy freezing rain |
| 71 | Slight snow |
| 73 | Moderate snow |
| 75 | Heavy snow |
| 77 | Snow grains |
| 80 | Slight rain showers |
| 81 | Moderate rain showers |
| 82 | Violent rain showers |
| 85 | Slight snow showers |
| 86 | Heavy snow showers |
| 95 | Thunderstorm |
| 96 | Thunderstorm with slight hail |
| 99 | Thunderstorm with heavy hail |

> **Note:** Thunderstorm detection (codes 95, 96, 99) is limited because ERA5 reanalysis lacks atmospheric stability data. These codes are derived from cloud cover + precipitation analysis only.

## Implementation

```
wxdata/
├── fetch.py          # CLI — python fetch.py --mountain "…" --start … --end …
├── api.py            # Open-Meteo Archive API client + WMO code lookup
├── db.py             # SQLite schema + CRUD
├── mountains.py      # Mountain registry
├── requirements.txt  # requests, click
├── .gitignore        # excludes wxdata.db
└── wxdata.db         # created on first run (gitignored)
```

