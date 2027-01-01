"""For packages that read scanned scripts: plug in a ``Reader``; that mark written answers: a ``Marker``; or that
count how many a place may have read: an ``Allowance``."""
from ..application.ports import Allowance, Marker, Reader  # noqa: F401
