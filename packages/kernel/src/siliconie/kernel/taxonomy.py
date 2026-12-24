"""What packages are for: tiers, a fixed category tree, and tidy tags (Tags and Taxonomy design, T1-T8).

A package says, in its manifest, one line about itself, its tier, one to three categories (its main one first)
and up to ten tags:

    Manifest(name="school_fees", ..., summary="Collect school fees by mobile money.", tier="domain",
             categories=["sectors.education", "payments.mobile_money"], tags=["tz", "ussd"])

The tree changes only through the kernel. A renamed category keeps its old code in ``ALIASES`` for one minor
version.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from .errors import ConfigurationError

KERNEL, CORE, SUPPORTING, DOMAIN, INTEGRATION = "kernel", "core", "supporting", "domain", "integration"
TIERS = {
    KERNEL: "The pipeline every call runs through",
    CORE: "Who, where, and what they may do",
    SUPPORTING: "Shared services other packages use",
    DOMAIN: "A business area apps are built from",
    INTEGRATION: "Connects an outside service",
}
# Only the framework's own packages may call themselves kernel or core.
FOUNDATION = {"kernel": KERNEL, "actor": CORE, "identity": CORE, "container": CORE, "authority": CORE}

CATEGORIES: dict[str, tuple[str, dict[str, str]]] = {
    "foundation": ("Foundation", {"runtime": "Runtime", "identity": "Identity", "structure": "Structure",
                                  "access": "Access"}),
    "communication": ("Communication", {"notifications": "Notifications", "email": "Email", "sms": "SMS",
                                        "push": "Push", "chat": "Chat"}),
    "payments": ("Payments", {"mobile_money": "Mobile money", "cards": "Cards", "bank": "Bank transfers",
                              "wallets": "Wallets", "payouts": "Payouts"}),
    "commerce": ("Commerce", {"catalogue": "Catalogue", "orders": "Orders", "billing": "Billing",
                              "subscriptions": "Subscriptions", "invoicing": "Invoicing"}),
    "finance": ("Finance", {"accounting": "Accounting", "budgeting": "Budgeting", "tax": "Tax"}),
    "people": ("People", {"hr": "Human resources", "payroll": "Payroll", "attendance": "Attendance",
                          "recruitment": "Recruitment"}),
    "customers": ("Customers", {"crm": "CRM", "support": "Support", "marketing": "Marketing"}),
    "content": ("Content", {"files": "Files", "media": "Media", "documents": "Documents",
                            "publishing": "Publishing"}),
    "work": ("Work", {"tasks": "Tasks", "approvals": "Approvals", "workflow": "Workflow",
                      "scheduling": "Scheduling", "forms": "Forms"}),
    "data": ("Data", {"reporting": "Reporting", "analytics": "Analytics", "search": "Search",
                      "exchange": "Import and export", "ai": "AI"}),
    "compliance": ("Compliance", {"audit": "Audit", "consent": "Consent", "privacy": "Privacy", "legal": "Legal"}),
    "location": ("Location", {"maps": "Maps", "addresses": "Addresses"}),
    "sectors": ("Sectors", {"education": "Education", "health": "Health", "agriculture": "Agriculture",
                            "hospitality": "Hospitality", "transport": "Transport",
                            "finance_services": "Financial services"}),
}
ALIASES: dict[str, str] = {}  # old code -> new code, kept for one minor version after a rename

SUGGESTED_TAGS = ["tz", "ke", "ug", "rw", "ussd", "offline", "realtime", "multi-currency", "webhooks", "rest"]

MAX_SUMMARY, MAX_CATEGORIES, MAX_TAGS = 120, 3, 10
_TAG = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}[a-z0-9]$")
LINK_KINDS = ("source", "docs", "issues", "home")


def codes() -> set[str]:
    out = set(CATEGORIES)
    for top, (_label, leaves) in CATEGORIES.items():
        out |= {f"{top}.{leaf}" for leaf in leaves}
    return out


def label(code: str) -> str:
    top, _, leaf = code.partition(".")
    found = CATEGORIES.get(top)
    if found is None:
        return code
    return found[0] if not leaf else f"{found[0]}: {found[1].get(leaf, leaf)}"


def tree() -> list[dict]:
    """The category tree with labels, for clients and the spec."""
    return [{"code": top, "label": lbl, "children": [{"code": f"{top}.{leaf}", "label": name}
                                                    for leaf, name in leaves.items()]}
            for top, (lbl, leaves) in CATEGORIES.items()]


def check(package: str, *, summary: str, tier: str, categories: Iterable[str], tags: Iterable[str],
          links: Mapping[str, str]) -> tuple[str, list[str], list[str]]:
    """Check a manifest's description. Answers the tier, categories (aliases resolved) and tags. Every field is
    optional; when a package gives any, they are checked."""
    def fail(why: str) -> ConfigurationError:
        return ConfigurationError(f"{package}: {why}")

    if len(summary) > MAX_SUMMARY or "\n" in summary:
        raise fail(f"the summary is one line of at most {MAX_SUMMARY} characters")
    if tier:
        if tier not in TIERS:
            raise fail(f"the tier {tier!r} is not one of {', '.join(TIERS)}")
        if tier in (KERNEL, CORE) and FOUNDATION.get(package) != tier:
            raise fail(f"only the framework's own packages are in the {tier!r} tier")
    cats = [ALIASES.get(c, c) for c in categories]
    if len(cats) > MAX_CATEGORIES or len(set(cats)) != len(cats):
        raise fail(f"name at most {MAX_CATEGORIES} different categories")
    known = codes()
    for c in cats:
        if c not in known:
            raise fail(f"{c!r} is not a category; see siliconie.kernel.taxonomy")
    tags = list(tags)
    if len(tags) > MAX_TAGS or len(set(tags)) != len(tags):
        raise fail(f"give at most {MAX_TAGS} different tags")
    for t in tags:
        if not isinstance(t, str) or not _TAG.match(t):
            raise fail(f"the tag {t!r} is not tidy: lower-case letters, digits and hyphens, 2-32 characters")
        if t in known or t.replace("-", "_") in {c.rpartition(".")[2] for c in cats}:
            raise fail(f"the tag {t!r} only repeats a category")
    for kind, url in links.items():
        if kind not in LINK_KINDS or not isinstance(url, str) or not url.startswith("https://"):
            raise fail(f"links are {', '.join(LINK_KINDS)}, each an https address")
    return tier, cats, tags
