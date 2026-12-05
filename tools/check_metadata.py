"""Keep each package's pyproject.toml and spec/taxonomy.json in step with what the manifests say (Tags and
Taxonomy design, T7). The manifest is the source.

    python tools/check_metadata.py           # fail when anything drifted
    python tools/check_metadata.py --write   # rewrite the keywords, descriptions and the spec
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "testproject.authority_settings")


def expected_keywords(m) -> list[str]:
    words = ["siliconie", m.tier, *m.categories, *m.tags]
    return list(dict.fromkeys(w for w in words if w))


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
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        print("Run python tools/check_metadata.py --write and commit the result.", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main("--write" in sys.argv[1:]))
