"""Settings for the geo package's tests: geo on the kernel, with actor for the people who sign in."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.geo"]
