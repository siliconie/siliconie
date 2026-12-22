"""Settings for the affiliates package's tests: commissions from orders and from the platform's fees, paid into
wallets."""
from .commerce_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.wallet", "siliconie.affiliates"]  # noqa: F405
