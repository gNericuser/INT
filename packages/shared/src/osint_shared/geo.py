from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Point, shape


def centroid_of(geometry: dict[str, Any]) -> tuple[float, float]:
    """Return (lon, lat) centroid of a GeoJSON geometry dict."""
    c = shape(geometry).centroid
    return (c.x, c.y)


def parse_bbox(value: str) -> tuple[float, float, float, float]:
    """Parse 'minLon,minLat,maxLon,maxLat' into a tuple."""
    parts = [float(p.strip()) for p in value.split(",")]
    if len(parts) != 4:
        raise ValueError(f"bbox must have 4 comma-separated numbers, got: {value!r}")
    w, s, e, n = parts
    if not (-180 <= w <= 180 and -180 <= e <= 180 and -90 <= s <= 90 and -90 <= n <= 90):
        raise ValueError(f"bbox out of range: {value!r}")
    return (w, s, e, n)


def bbox_of(geometry: dict[str, Any]) -> tuple[float, float, float, float]:
    minx, miny, maxx, maxy = shape(geometry).bounds
    return (minx, miny, maxx, maxy)


def intersects_point(geometry: dict[str, Any], lon: float, lat: float) -> bool:
    return shape(geometry).intersects(Point(lon, lat))


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
