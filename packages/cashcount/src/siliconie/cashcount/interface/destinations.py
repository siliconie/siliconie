"""For packages that take what count sheets post: subclass ``Destination``, plug it in, and refuse with these."""
from ..application.ports import Destination
from ..domain.errors import Refused, Rejected

__all__ = ["Destination", "Refused", "Rejected"]
