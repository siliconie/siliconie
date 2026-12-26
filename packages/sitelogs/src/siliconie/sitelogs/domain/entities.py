"""Sites and their daily logs. A log is one site's day: the weather, who was on site by trade, the equipment that
worked, the work done, deliveries, visitors and delays. It is written while the day goes, signed by whoever ran the
site, then countersigned by someone else; after that it never changes, and remarks are added instead."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

DRAFT, SIGNED, COUNTERSIGNED = "draft", "signed", "countersigned"
WEATHER = ("sunny", "cloudy", "rain", "heavy_rain", "windy", "storm")
DELAYS = ("weather", "materials", "labour", "equipment", "design", "client", "permits", "access", "other")
PARTS = ("weather", "workforce", "equipment", "work", "deliveries", "visitors", "delays", "notes", "photos")


@dataclass
class Site:
    id: UUID
    container_id: UUID
    name: str
    code: str = ""
    address: str = ""
    project_id: UUID | None = None  # the project in `projects`, when there is one
    manager_id: UUID | None = None
    active: bool = True
    created_at: datetime | None = None


@dataclass
class Log:
    id: UUID
    container_id: UUID
    site_id: UUID
    day: date
    status: str = DRAFT
    weather: dict = field(default_factory=dict)  # {"morning", "afternoon", "rain_mm", "temperature"}
    workforce: list = field(default_factory=list)  # [{"trade", "count", "company"}]
    equipment: list = field(default_factory=list)  # [{"name", "hours", "idle_hours"}]
    work: list = field(default_factory=list)  # ["Cast slab, grid A-C"]
    deliveries: list = field(default_factory=list)  # [{"item", "quantity", "supplier", "note"}]
    visitors: list = field(default_factory=list)  # [{"name", "organisation", "purpose"}]
    delays: list = field(default_factory=list)  # [{"cause", "hours", "note"}]
    notes: str = ""
    photos: list = field(default_factory=list)  # storage file ids
    written_by: UUID | None = None
    signed_by: UUID | None = None
    signed_at: datetime | None = None
    countersigned_by: UUID | None = None
    countersigned_at: datetime | None = None
    returned: str = ""  # why the countersigner sent it back, the last time
    remarks: list = field(default_factory=list)  # [{"by", "at", "text"}], after countersigning
