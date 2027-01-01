"""Where storage is installed: a teacher's scheme file is opened as its text and tables. A PDF needs the server to have
pdftotext (poppler); without it, a PDF can't be read."""
from __future__ import annotations

import csv
import io
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Invalid, NotFound, plugin

from ..application.ports import Opener
from ..domain.errors import Refused, Rejected
from ..domain.sheet import tables, word_tables, word_text

MOST = 5 * 1024 * 1024


def _pdf(data: bytes) -> str:
    tool = shutil.which("pdftotext")
    if tool is None:
        raise Refused("scheme_pdf_not_readable")
    try:
        with tempfile.TemporaryDirectory() as folder:  # not every pdftotext reads what is piped to it
            kept = Path(folder) / "scheme.pdf"
            kept.write_bytes(data)
            done = subprocess.run([tool, "-layout", "-enc", "UTF-8", str(kept), "-"], capture_output=True, timeout=25,
                                  check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise Refused("scheme_pdf_not_readable") from None
    text = done.stdout.decode("utf-8", "replace")
    if done.returncode or not text.strip():
        raise Refused("scheme_pdf_not_readable")
    return text


def opened(data: bytes) -> tuple[str, list[list[list[str]]]]:
    """A document's text and its tables, by what the file is and not by its name. Empty when it is none of these."""
    if data.startswith(b"%PDF"):
        return _pdf(data), []
    if data.startswith(b"PK"):
        words = word_text(data)
        if words:
            return words, word_tables(data)
        found = tables(data)
        return "\n".join(" | ".join(c for c in row if c) for t in found for row in t if any(row)), found
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "" if b"\0" in data[:4096] else data.decode("cp1252", "replace")
    if "\0" in text:
        return "", []
    found = []
    for mark in (",", ";"):  # a spreadsheet saved as text
        try:
            rows = list(csv.reader(io.StringIO(text[:2_000_000]), delimiter=mark))
        except csv.Error:
            continue
        if rows and sum(len(r) > 1 for r in rows) * 2 > len(rows):
            found.append(rows)
    return text, found


@plugin("storage", default=True)
class FromStorage(Opener):
    def open(self, ctx: Any, file: str) -> tuple[str, list[list[list[str]]]]:
        from siliconie.storage.interface import api as storage

        try:
            kind, data = storage.read(ctx, UUID(str(file)), most=MOST)
        except (ValueError, NotFound, Invalid, Conflict):
            raise Refused("scheme_not_readable") from None
        text, found = ("", []) if kind.startswith("image/") else opened(data)
        if not text.strip():
            raise Rejected("file", "scheme_file_not_known")
        return text, found


PLUGINS = [FromStorage]
LISTENERS: list[Any] = []
