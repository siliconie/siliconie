"""Distances on the earth's surface."""
from __future__ import annotations

import math

EARTH_KM = 6371.0088  # mean radius
KM_PER_DEGREE = 111.0


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """The great-circle distance between two (lat, lng) points."""
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(h)))


def box(centre: tuple[float, float], km: float) -> tuple[float, float, float, float]:
    """South, north, west and east edges of a box holding every point within ``km`` of ``centre``: a cheap first
    filter before measuring."""
    lat, lng = centre
    d_lat = km / KM_PER_DEGREE
    d_lng = km / max(1e-6, KM_PER_DEGREE * math.cos(math.radians(lat)))
    return lat - d_lat, lat + d_lat, lng - d_lng, lng + d_lng
