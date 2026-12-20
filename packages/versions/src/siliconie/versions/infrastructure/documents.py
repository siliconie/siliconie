"""The kind of repository versions brings itself: a document in sections, for a policy, a manual or a plan."""
from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from siliconie.kernel import plugin

from ..application.ports import Kind
from ..domain import entities as e
from ..domain.content import FILE, Field, ItemType


@plugin("document")
class Document(Kind):
    type = e.DOCUMENT
    label = _("Document")
    items = (ItemType("section", _("Section"), fields=(Field("attachments", FILE, _("Attachments"), many=True),)),)
