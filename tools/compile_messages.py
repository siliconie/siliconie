"""Compile every package's .po files into .mo files, without GNU gettext.

    python tools/compile_messages.py          # write the .mo files
    python tools/compile_messages.py --check  # fail if a .mo file is out of date (used in CI)

Handles the plain catalogues the framework uses: single-line or continued msgid/msgstr, no plurals or contexts.
"""
from __future__ import annotations

import ast
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_po(path: Path) -> dict[str, str]:
    messages: dict[str, str] = {}
    key = value = None
    field = None
    for raw in path.read_text(encoding="utf-8").splitlines() + [""]:
        line = raw.strip()
        if line.startswith("msgid "):
            if key is not None:
                messages[key] = value or ""
            key, value, field = ast.literal_eval(line[6:]), "", "id"
        elif line.startswith("msgstr "):
            value, field = ast.literal_eval(line[7:]), "str"
        elif line.startswith('"'):
            text = ast.literal_eval(line)
            if field == "id":
                key += text
            elif field == "str":
                value += text
        elif line.startswith(("msgid_plural", "msgctxt", "msgstr[")):
            raise SystemExit(f"{path}: plurals and contexts are not supported here")
    if key is not None:
        messages[key] = value or ""
    return {k: v for k, v in messages.items() if v or k == ""}


def mo_bytes(messages: dict[str, str]) -> bytes:
    keys = sorted(messages)
    ids = [k.encode() for k in keys]
    strs = [messages[k].encode() for k in keys]
    n = len(keys)
    ids_start = 7 * 4
    strs_start = ids_start + n * 8
    data_start = strs_start + n * 8
    id_table, str_table, data = [], [], b""
    for b in ids:
        id_table.append((len(b), data_start + len(data)))
        data += b + b"\0"
    for b in strs:
        str_table.append((len(b), data_start + len(data)))
        data += b + b"\0"
    out = struct.pack("<7I", 0x950412DE, 0, n, ids_start, strs_start, 0, 0)
    out += b"".join(struct.pack("<2I", *e) for e in id_table)
    out += b"".join(struct.pack("<2I", *e) for e in str_table)
    return out + data


def main() -> int:
    check = "--check" in sys.argv
    stale = []
    for po in sorted(ROOT.glob("packages/*/src/**/locale/*/LC_MESSAGES/*.po")):
        mo = po.with_suffix(".mo")
        content = mo_bytes(read_po(po))
        if mo.exists() and mo.read_bytes() == content:
            continue
        if check:
            stale.append(mo)
        else:
            mo.write_bytes(content)
            print(f"wrote {mo.relative_to(ROOT)}")
    for mo in stale:
        print(f"out of date: {mo.relative_to(ROOT)} (run python tools/compile_messages.py)")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
