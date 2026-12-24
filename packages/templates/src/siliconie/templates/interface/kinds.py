"""What a package needs to let people make its things from templates: subclass ``Kind`` and register it as a
plugin. Raise ``Rejected(field, code)`` for a payload that won't do, ``Refused(code)`` when it can't be done."""
from ..application.ports import Kind
from ..domain.errors import Refused, Rejected

__all__ = ["Kind", "Refused", "Rejected"]
