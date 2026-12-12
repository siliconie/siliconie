"""Django finds logistics' models here; they live in the infrastructure layer."""
from .infrastructure.models import Carrier, Driver, Shipment, Step, Vehicle, Zone  # noqa: F401
