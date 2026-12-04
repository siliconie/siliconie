"""Identifiers. Every id the kernel makes is a UUID version 7: unique, unguessable enough for public use, and
ordered by time so new rows land at the end of an index."""
from __future__ import annotations

import os
import time
import uuid


def new_id() -> uuid.UUID:
    """A new UUID version 7."""
    make = getattr(uuid, "uuid7", None)  # Python 3.14 and newer
    if make is not None:
        return make()
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76
    value |= ((rand >> 68) & 0xFFF) << 64
    value |= 0b10 << 62
    value |= rand & ((1 << 62) - 1)
    return uuid.UUID(int=value)
