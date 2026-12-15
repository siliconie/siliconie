"""Settings for the logistics package's tests: logistics with commerce, so deliveries for orders are tried too."""
from .commerce_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.tracking", "siliconie.assets", "siliconie.roster", "siliconie.pricing",
                  "siliconie.documents", "siliconie.routing",
                  "siliconie.settlement", "siliconie.claims", "siliconie.logistics"]  # noqa: F405
