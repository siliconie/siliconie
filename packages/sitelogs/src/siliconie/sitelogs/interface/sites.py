"""For packages that know about a site: subclass ``AboutSite``, give it a ``key``, plug it in, and a site's period
summary in sitelogs shows what ``summary`` answers under that key."""
from ..application.ports import AboutSite

__all__ = ["AboutSite"]
