"""Settings for the tender package's tests: tender on the packages it is built from."""
from .credentials_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.boq", "siliconie.approvals", "siliconie.scoring",  # noqa: F405
                  "siliconie.tender"]
