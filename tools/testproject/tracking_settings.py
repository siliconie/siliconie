"""Settings for the tracking package's tests: tracking on the kernel and geo, with actor for the people who sign
in."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.geo", "siliconie.tracking"]
