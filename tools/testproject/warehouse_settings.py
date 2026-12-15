"""Settings for the warehouse package's tests: the warehouse with customs, for goods in bond."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.geo", "siliconie.settlement", "siliconie.customs",  # noqa: F405
                  "siliconie.warehouse"]
