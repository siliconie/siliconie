"""Keep each package's pyproject.toml and spec/taxonomy.json in step with what the manifests say (Tags and
Taxonomy design, T7). The manifest is the source. Also checks that every error code and field code a package
raises without words of its own is explained by some manifest, so clients never show a bare code, and that the
kernel can call what each package declares for exporting and erasing a person's data.

    python tools/check_metadata.py           # fail when anything drifted
    python tools/check_metadata.py --write   # rewrite the keywords, descriptions and the spec
"""
from __future__ import annotations

import inspect
import json
import os
import pathlib
import re
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "testproject.all_settings")


def expected_keywords(m) -> list[str]:
    words = ["siliconie", m.tier, *m.categories, *m.tags]
    return list(dict.fromkeys(w for w in words if w))


# Codes raised with no message: `Error(code="x")`, `Blocked("x")`, `Rejected("field", "x")`, `fields={"f": "x"}`.
_ERRORS = "Unauthenticated|Forbidden|NotFound|Conflict|Invalid|Limited|NotEntitled"
_BARE_CODE = re.compile(rf'\b(?:{_ERRORS})\(code="([a-z_]+)"\)')
_BARE_BLOCKED = re.compile(r'\bBlocked\("([a-z_]+)"\)')
_FIELD_CODE = re.compile(r'\bRejected\("[a-z_]+", *"([a-z_]+)"|fields=\{"[a-z_]+": *"([a-z_]+)"\}')


def unexplained() -> list[str]:
    from siliconie.kernel import errors

    problems = []
    for path in sorted((ROOT / "packages").glob("*/src/siliconie/*/**/*.py")):
        text = path.read_text(encoding="utf-8")
        where = path.relative_to(ROOT)
        for code in _BARE_CODE.findall(text) + _BARE_BLOCKED.findall(text):
            if code not in errors.messages:
                problems.append(f"{where}: the error code {code!r} has no message in any manifest")
        for found in _FIELD_CODE.findall(text):
            code = found[0] or found[1]
            if code not in errors.field_messages:
                problems.append(f"{where}: the field code {code!r} has no message in any manifest")
    return problems


def uncallable() -> list[str]:
    """Personal data whose functions do not take what the kernel gives them: the context and the person."""
    from siliconie.kernel.personal import personal_data

    problems = []
    for item in personal_data.all():
        for what, fn in (("export", item.export), ("erase", item.erase)):
            try:
                inspect.signature(fn).bind(None, None)
            except TypeError:
                problems.append(f"{item.name}: {what} must take (ctx, person)")
        if inspect.signature(item.erase).return_annotation in (None, "None"):
            problems.append(f"{item.name}: erase must answer how many records it erased")
    return problems


def main(write: bool) -> int:
    import django

    django.setup()
    from siliconie.kernel.packages import installed
    from siliconie.kernel.taxonomy import ALIASES, SUGGESTED_TAGS, TIERS, tree

    problems = []
    for name, m in sorted(installed.items()):
        path = ROOT / "packages" / name / "pyproject.toml"
        if not path.exists():
            continue
        if not (m.summary and m.tier and m.categories):
            problems.append(f"{name}: the manifest needs a summary, a tier and at least one category")
            continue
        text = path.read_text(encoding="utf-8")
        project = tomllib.loads(text)["project"]
        want_kw, want_desc = expected_keywords(m), m.summary
        if project.get("keywords") == want_kw and project.get("description") == want_desc:
            continue
        if not write:
            problems.append(f"{name}: pyproject.toml keywords or description differ from the manifest")
            continue
        text = re.sub(r'^description = ".*"$', f"description = {json.dumps(want_desc)}", text, count=1, flags=re.M)
        line = "keywords = [" + ", ".join(json.dumps(k) for k in want_kw) + "]"
        if re.search(r"^keywords = \[.*\]$", text, flags=re.M):
            text = re.sub(r"^keywords = \[.*\]$", line, text, count=1, flags=re.M)
        else:
            text = re.sub(r"^(requires-python = .*)$", rf"\1\n{line}", text, count=1, flags=re.M)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")

    spec = {"$comment": "Written by tools/check_metadata.py from siliconie.kernel.taxonomy; do not edit by hand.",
            "tiers": [{"code": k, "label": v} for k, v in TIERS.items()], "categories": tree(),
            "aliases": ALIASES, "suggested_tags": SUGGESTED_TAGS}
    spec_text = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    spec_path = ROOT / "spec" / "taxonomy.json"
    if not spec_path.exists() or spec_path.read_text(encoding="utf-8") != spec_text:
        if write:
            spec_path.write_text(spec_text, encoding="utf-8")
            print(f"wrote {spec_path.relative_to(ROOT)}")
        else:
            problems.append("spec/taxonomy.json differs from siliconie.kernel.taxonomy")
    wrong = uncallable()
    for p in wrong:
        print(p, file=sys.stderr)
    explained = unexplained()
    for p in problems + explained:
        print(p, file=sys.stderr)
    if explained:
        print("Explain these codes in the package's messages.py.", file=sys.stderr)
        problems += explained
    if problems:
        print("Run python tools/check_metadata.py --write and commit the result.", file=sys.stderr)
    return 1 if problems or wrong else 0


if __name__ == "__main__":
    sys.exit(main("--write" in sys.argv[1:]))
