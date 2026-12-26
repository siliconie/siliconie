"""Django finds the models here; they live in infrastructure."""
from .infrastructure.models import Admission, Bed, Counter, Round, Ward  # noqa: F401
