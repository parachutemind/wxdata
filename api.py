from typing import List

import requests

_BASE_URL = "https://archive-api.open-meteo.com/v1/archive"

_HOURLY_VARS = [
    "temperature_2m",
    "windspeed_10m",
    "winddirection_10m",
    "windgusts_10m",
    "precipitation",
    "snowfall",
    "snow_depth",
    "cloud_cover",
    "weather_code",
]

_SESSION = requests.Session()
_SESSION.headers["User-Agent"] = "wxdata/1.0 (mountain-historical-weather)"

# WMO Weather Interpretation Codes as defined by Open-Meteo.
# Full reference: https://open-meteo.com/en/docs#weathervariables
_WMO_DESCRIPTIONS: dict = {
    0:  "Clear sky",
    1:  "Mainly clear",
    2:  "Partly cloudy",
    3:  "Overcast",
    45: "Fog",
    48: "Icy fog (depositing rime)",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Heavy freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def wmo_description(code) -> str:
    """Return a human-readable label for a WMO weather code, or 'Unknown' if unmapped."""
    if code is None:
        return None
    return _WMO_DESCRIPTIONS.get(int(code), f"Unknown ({code})")


def fetch_historical(
    lat: float,
    lon: float,
    elevation_m: float,
    start_date: str,
    end_date: str,
) -> List[dict]:
    """Fetch hourly historical weather from Open-Meteo Archive API.

    Returns a list of dicts, one per hour, ready for insert_observations().
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "elevation": elevation_m,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": ",".join(_HOURLY_VARS),
        "wind_speed_unit": "kn",
        "timezone": "UTC",
    }

    response = _SESSION.get(_BASE_URL, params=params, timeout=60)

    if response.status_code == 429:
        raise RuntimeError("Open-Meteo rate limit reached. Wait a few seconds and retry.")
    response.raise_for_status()

    data = response.json()
    if data.get("error"):
        raise RuntimeError(f"Open-Meteo API error: {data.get('reason', data)}")

    hourly = data["hourly"]
    times = hourly["time"]

    return [
        {
            "timestamp": times[i],
            "temperature_c": hourly["temperature_2m"][i],
            "windspeed_10m_kts": hourly["windspeed_10m"][i],
            "winddirection_10m_deg": hourly["winddirection_10m"][i],
            "windgusts_10m_kts": hourly["windgusts_10m"][i],
            "precipitation_mm": hourly["precipitation"][i],
            "snowfall_cm": hourly["snowfall"][i],
            "snow_depth_m": hourly["snow_depth"][i],
            "cloud_cover_pct": hourly["cloud_cover"][i],
            "weather_code": hourly["weather_code"][i],
            "weather_description": wmo_description(hourly["weather_code"][i]),
        }
        for i in range(len(times))
    ]
