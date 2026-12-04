"""The four layers inside every package, and the check that keeps them apart.

    siliconie/<package>/
      domain/          entities, value objects, rules, repository protocols, domain errors
      application/     use cases and plug-ins, working through the domain's protocols
      infrastructure/  Django models, repositories, clients for outside services
      interface/       the package's operations, and read APIs for other packages
      manifest.py, apps.py, models.py, migrations/, management/   wiring at the root

Dependencies point inward. What each layer may import:

    domain          the standard library and its own domain
    application     + its own application, and the kernel
    infrastructure  + its own infrastructure, Django and third-party libraries
    interface       its own domain, application and interface, and the kernel

The root modules wire the package together and may import any of its layers. Another Siliconie package is
reached only through its ``interface``, never its internals. A package checks itself in its tests:

    class IdentityLayers(LayerTests):
        package = "siliconie.identity"
"""
from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

LAYERS = ("domain", "application", "infrastructure", "interface")
ROOT = "root"

_INWARD = {
    "domain": {"domain"},
    "application": {"domain", "application"},
    "infrastructure": {"domain", "application", "infrastructure"},
    "interface": {"domain", "application", "interface"},
    ROOT: set(LAYERS),
}
_KERNEL_ALLOWED = {"application", "infrastructure", "interface", ROOT}
_OUTSIDE_ALLOWED = {"infrastructure", ROOT}  # Django and third-party libraries


@dataclass(frozen=True)
class Violation:
    module: str
    line: int
    imported: str
    reason: str

    def __str__(self) -> str:
        return f"{self.module}:{self.line} imports {self.imported}: {self.reason}"


def layer_of(package: str, module: str) -> str:
    rest = module[len(package):].lstrip(".").split(".")
    return rest[0] if rest and rest[0] in LAYERS else ROOT


def _imports(tree: ast.AST, module: str, is_package: bool):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = module.split(".")
                base = base[: len(base) - node.level + (1 if is_package else 0)]
                name = ".".join(base + ([node.module] if node.module else []))
                if node.module is None:
                    for alias in node.names:
                        yield node.lineno, f"{name}.{alias.name}"
                    continue
            else:
                name = node.module or ""
            yield node.lineno, name


def check_source(package: str, module: str, source: str, *, is_package: bool = False) -> list[Violation]:
    layer = layer_of(package, module)
    found = []
    for line, name in _imports(ast.parse(source), module, is_package):
        top = name.split(".")[0]
        if name == "__future__" or top in sys.stdlib_module_names:
            continue
        if name == package or name.startswith(package + "."):
            target = layer_of(package, name)
            if target == ROOT and layer != ROOT:
                found.append(Violation(module, line, name, f"the {layer} layer cannot import the package's wiring"))
            elif target != ROOT and target not in _INWARD[layer]:
                found.append(Violation(module, line, name, f"the {layer} layer cannot import the {target} layer"))
        elif name == "siliconie.kernel" or name.startswith("siliconie.kernel."):
            if layer not in _KERNEL_ALLOWED:
                found.append(Violation(module, line, name, f"the {layer} layer cannot import the kernel"))
        elif top == "siliconie":
            parts = name.split(".")
            if len(parts) < 3 or parts[2] != "interface":
                found.append(Violation(module, line, name, "another package is reached only through its interface"))
            elif layer == "domain":
                found.append(Violation(module, line, name, "the domain layer cannot import another package"))
        elif layer not in _OUTSIDE_ALLOWED:
            found.append(Violation(module, line, name, f"the {layer} layer cannot import {top}"))
    return found


def check(package: str) -> list[Violation]:
    """Every layer violation in an installed package."""
    spec = find_spec(package)
    if spec is None or not spec.submodule_search_locations:
        raise LookupError(f"{package} is not an installed package")
    base = Path(list(spec.submodule_search_locations)[0])
    found: list[Violation] = []
    for path in sorted(base.rglob("*.py")):
        rel = path.relative_to(base)
        if "migrations" in rel.parts:
            continue
        is_package = path.name == "__init__.py"
        parts = list(rel.with_suffix("").parts)
        if is_package:
            parts = parts[:-1]
        module = ".".join([package, *parts])
        found += check_source(package, module, path.read_text(encoding="utf-8"), is_package=is_package)
    return found


def missing_layers(package: str) -> list[str]:
    spec = find_spec(package)
    base = Path(list(spec.submodule_search_locations)[0])
    return [layer for layer in LAYERS if not (base / layer / "__init__.py").exists()]
