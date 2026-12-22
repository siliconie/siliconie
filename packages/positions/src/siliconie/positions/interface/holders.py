"""For a package that keeps who holds positions, such as employment: subclass ``Holders`` and register it as a
plugin, returning the people holding each position now.

    from siliconie.positions.interface.holders import Holders
"""
from ..application.ports import Holders

__all__ = ["Holders"]
