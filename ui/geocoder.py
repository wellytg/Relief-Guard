"""
geocoder.py — Convert zip codes / addresses to {lat, lon}.

Primary:  pgeocode (offline US zip DB, no network, no rate limit)
Fallback: Nominatim (OpenStreetMap HTTP API)
"""

import re
import math

import requests


_ZIP_RE = re.compile(r"^\d{5}(-\d{4})?$")


def _nominatim(address: str) -> dict | None:
    """Query Nominatim for any address string. Returns {lat, lon} or None."""
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": address, "format": "json", "limit": 1},
            headers={"User-Agent": "ReliefGuard/1.0"},
            timeout=5,
        )
        results = resp.json()
        if not results:
            return None
        return {"lat": float(results[0]["lat"]), "lon": float(results[0]["lon"])}
    except Exception:
        return None


def geocode(location: str) -> dict | None:
    """
    Convert a location string (US zip or address) to {lat, lon}.
    Returns None if geocoding fails.
    """
    if not location or not location.strip():
        return None

    location = location.strip()

    if _ZIP_RE.match(location):
        zip5 = location[:5]
        try:
            import pgeocode  # deferred so module is importable even without pgeocode installed at test time

            nomi = pgeocode.Nominatim("US")
            row = nomi.query_postal_code(zip5)
            lat = row["latitude"]
            lon = row["longitude"]
            if not (math.isnan(float(lat)) or math.isnan(float(lon))):
                return {"lat": float(lat), "lon": float(lon)}
        except Exception:
            pass
        # pgeocode failed or returned NaN — fall through to Nominatim
        return _nominatim(location)

    return _nominatim(location)
