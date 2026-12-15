"""Settings for the freight package's tests: freight with the schedules, settlement and claims it uses."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.geo", "siliconie.storage", "siliconie.schedules",  # noqa: F405
                  "siliconie.settlement", "siliconie.claims", "siliconie.freight"]
