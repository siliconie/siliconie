"""Analytics' Django models, where Django looks for them."""
from .infrastructure.models import (Batch, Consent, Event, Experiment, ItemDay, Link, Pair,  # noqa: F401
                                    SearchDay, Session)
