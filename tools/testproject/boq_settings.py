"""Settings for the boq package's tests: bills of quantities need only the kernel."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.boq"]
