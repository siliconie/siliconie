"""The kinds of link every installation has. A package adds its own the same way: a plug-in of ``links.kind``."""
from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import plugin

from ..application.ports import Kind


@plugin("related", default=True)
class Related(Kind):
    kind, label, inverse, symmetric = "related", _("related to"), _("related to"), True


@plugin("replaces", default=True)
class Replaces(Kind):
    kind, label, inverse, acyclic = "replaces", _("replaces"), _("replaced by"), True


@plugin("supports", default=True)
class Supports(Kind):
    kind, label, inverse = "supports", _("supports"), _("supported by")


@plugin("contradicts", default=True)
class Contradicts(Kind):
    kind, label, inverse, symmetric = "contradicts", _("contradicts"), _("contradicts"), True


@plugin("cites", default=True)
class Cites(Kind):
    kind, label, inverse = "cites", _("cites"), _("cited by")


@plugin("depends_on", default=True)
class DependsOn(Kind):
    kind, label, inverse, acyclic = "depends_on", _("depends on"), _("needed by"), True


KINDS = [Related, Replaces, Supports, Contradicts, Cites, DependsOn]
