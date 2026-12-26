"""Settings for the commerce package's tests: commerce on inventory and billing (with payments and PayLink), and
subscriptions, whose plans it sells too, and thread, where orders are talked about."""
from .billing_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.local_disk", "siliconie.inventory",  # noqa: F405
                  "siliconie.geo", "siliconie.subscriptions", "siliconie.engagement", "siliconie.thread",
                  "siliconie.commerce"]
