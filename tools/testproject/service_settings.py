"""Settings for the service package's tests: service accounts on the kernel, actor and identity."""
from .settings import *  # noqa: F401,F403

INSTALLED_APPS = ["siliconie.kernel", "siliconie.actor", "siliconie.identity", "siliconie.service"]
