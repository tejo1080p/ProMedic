"""Nearby pharmacies from OpenStreetMap (Overpass API) with Nominatim geocoding. Free, no key."""

import logging
import math
import time

import httpx

logger = logging.getLogger(__name__)
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
NOMINATIM = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "ProMedicPlus-demo/1.0 (portfolio demo)"}
_cache: dict[tuple, tuple[float, list[dict]]] = {}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def geocode(place: str) -> tuple[float, float, str] | None:
    r = httpx.get(
        NOMINATIM, params={"q": place, "format": "json", "limit": 1, "countrycodes": "in"}, headers=HEADERS, timeout=15
    )
    r.raise_for_status()
    data = r.json()
    if not data:
        return None
    return float(data[0]["lat"]), float(data[0]["lon"]), data[0]["display_name"]


def nearby(lat: float, lon: float, radius_km: float = 3.0, limit: int = 40) -> list[dict]:
    key = (round(lat, 3), round(lon, 3), round(radius_km, 1))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    m = int(radius_km * 1000)
    q = (
        f'[out:json][timeout:20];(node["amenity"="pharmacy"](around:{m},{lat},{lon});'
        f'way["amenity"="pharmacy"](around:{m},{lat},{lon}););out center tags {limit * 2};'
    )
    last: Exception | None = None
    for url in OVERPASS:
        try:
            r = httpx.post(url, data={"data": q}, headers=HEADERS, timeout=30)
            r.raise_for_status()
            els = r.json().get("elements", [])
            break
        except Exception as e:  # mirror down or rate-limited
            last = e
            logger.warning("overpass %s failed: %s", url, type(e).__name__)
    else:
        raise RuntimeError("The map service is busy.") from last
    out = []
    for e in els:
        plat, plon = e.get("lat") or e.get("center", {}).get("lat"), e.get("lon") or e.get("center", {}).get("lon")
        if plat is None or plon is None:
            continue
        t = e.get("tags", {})
        addr = ", ".join(
            x for x in [t.get("addr:housenumber"), t.get("addr:street"), t.get("addr:suburb"), t.get("addr:city")] if x
        )
        out.append(
            {
                "name": t.get("name", "Pharmacy (unnamed)"),
                "address": t.get("addr:full") or addr or "Address not listed",
                "lat": plat,
                "lon": plon,
                "distance_km": round(haversine_km(lat, lon, plat, plon), 2),
                "phone": t.get("phone") or t.get("contact:phone"),
                "hours": t.get("opening_hours"),
            }
        )
    out.sort(key=lambda x: x["distance_km"])
    out = out[:limit]
    _cache[key] = (time.time(), out)
    return out
