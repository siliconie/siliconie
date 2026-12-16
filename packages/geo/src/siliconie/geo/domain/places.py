"""Rough points: the middle of a Tanzanian region (its main town) or of a well-known district, for an address typed
without a point. Good enough to put a trip's stops in a sensible order and say roughly how far it goes; never a
door to drive to."""
from __future__ import annotations

import re
from typing import Any, Mapping

Point = tuple[float, float]

# Each region's main town.
REGIONS: dict[str, Point] = {
    "arusha": (-3.3869, 36.6830),
    "dar es salaam": (-6.8161, 39.2803),
    "dodoma": (-6.1630, 35.7516),
    "geita": (-2.8710, 32.2340),
    "iringa": (-7.7700, 35.6900),
    "kagera": (-1.3317, 31.8122),
    "katavi": (-6.3436, 31.0694),
    "kigoma": (-4.8769, 29.6266),
    "kilimanjaro": (-3.3349, 37.3404),
    "lindi": (-9.9973, 39.7165),
    "manyara": (-4.2120, 35.7470),
    "mara": (-1.5000, 33.8000),
    "mbeya": (-8.9094, 33.4608),
    "morogoro": (-6.8210, 37.6612),
    "mtwara": (-10.2736, 40.1828),
    "mwanza": (-2.5164, 32.9175),
    "njombe": (-9.3333, 34.7667),
    "pwani": (-6.7667, 38.9167),
    "rukwa": (-7.9667, 31.6167),
    "ruvuma": (-10.6833, 35.6500),
    "shinyanga": (-3.6619, 33.4232),
    "simiyu": (-2.8000, 33.9833),
    "singida": (-4.8167, 34.7500),
    "songwe": (-9.1000, 32.9333),
    "tabora": (-5.0167, 32.8000),
    "tanga": (-5.0689, 39.0988),
    "mjini magharibi": (-6.1659, 39.2026),
    "kaskazini unguja": (-5.8770, 39.2530),
    "kusini unguja": (-6.1333, 39.2833),
    "kaskazini pemba": (-5.0567, 39.7281),
    "kusini pemba": (-5.2459, 39.7666),
}

# Other names people type for a region.
ALIASES: dict[str, str] = {
    "dar": "dar es salaam", "dsm": "dar es salaam", "daressalaam": "dar es salaam",
    "coast": "pwani", "zanzibar": "mjini magharibi", "unguja": "mjini magharibi",
    "zanzibar urban west": "mjini magharibi", "pemba": "kusini pemba", "kilimanjaro region": "kilimanjaro",
}

# Districts worth telling apart: the city districts, where most deliveries go.
DISTRICTS: dict[str, Point] = {
    "ilala": (-6.8260, 39.2600),
    "kinondoni": (-6.7700, 39.2400),
    "temeke": (-6.8800, 39.2500),
    "ubungo": (-6.7900, 39.2000),
    "kigamboni": (-6.8500, 39.3300),
    "arusha city": (-3.3869, 36.6830),
    "arusha": (-3.3869, 36.6830),
    "meru": (-3.3600, 36.8600),
    "moshi": (-3.3349, 37.3404),
    "nyamagana": (-2.5164, 32.9175),
    "ilemela": (-2.4700, 32.9300),
    "dodoma city": (-6.1630, 35.7516),
    "kibaha": (-6.7667, 38.9167),
    "bagamoyo": (-6.4333, 38.9000),
    "morogoro": (-6.8210, 37.6612),
    "tanga city": (-5.0689, 39.0988),
    "mbeya city": (-8.9094, 33.4608),
    "zanzibar town": (-6.1659, 39.2026),
}

_WORDS = re.compile(r"\b(region|mkoa( wa)?|district|wilaya( ya)?|municipal(ity)?|manispaa( ya)?|council)\b")


def _name(value: Any) -> str:
    found = _WORDS.sub(" ", str(value or "").lower().replace("-", " "))
    return " ".join(found.split())


def rough_point(address: Mapping[str, Any]) -> Point | None:
    """The middle of the address's district if it is a known one, else of its region; None when neither is known.
    A district is only trusted when the region (if given) agrees with it, so "Arusha, Mwanza" is not Arusha."""
    region = _name(address.get("region"))
    region = ALIASES.get(region, region)
    district = _name(address.get("district"))
    near = REGIONS.get(region)
    found = DISTRICTS.get(district)
    if found is not None and (near is None or _close(found, near)):
        return found
    return near


def _close(a: Point, b: Point) -> bool:
    """Within about 150 km: a district this near the region's town is taken to be in it."""
    return abs(a[0] - b[0]) < 1.4 and abs(a[1] - b[1]) < 1.4
