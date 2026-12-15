"""Settings for the customs package's tests: customs with settlement for what clients owe."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.settlement", "siliconie.customs"]  # noqa: F405
