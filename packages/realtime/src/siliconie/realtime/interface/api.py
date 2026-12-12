"""What other packages use from realtime. Most never import it: they call the kernel's ``push`` and realtime,
when installed, delivers it. Call this one only to push without waiting for a transaction."""
from ..application.pushing import push  # noqa: F401
from ..domain.rules import group_of  # noqa: F401
