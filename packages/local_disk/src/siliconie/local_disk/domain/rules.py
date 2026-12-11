"""Which keys may become paths under the root, and which path each becomes."""
from __future__ import annotations

import re
from pathlib import Path

KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,99}(/[A-Za-z0-9][A-Za-z0-9_\-]{0,99}){0,9}$")


class BadKey(ValueError):
    pass


def path_for(root: Path, key: str) -> Path:
    """The file a key names under ``root``. Keys are letters, digits, ``_`` and ``-`` between slashes, so none
    can climb out of the root; this checks again all the same."""
    if not KEY.match(key or ""):
        raise BadKey(key)
    base = root.resolve()
    path = (base / key).resolve()
    if base not in path.parents:
        raise BadKey(key)
    return path
