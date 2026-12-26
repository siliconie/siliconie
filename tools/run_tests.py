"""Run the framework's tests on PostgreSQL, one package at a time, each with only what it needs installed.

    python tools/run_tests.py                     # every package
    python tools/run_tests.py kernel              # one package
    python tools/run_tests.py identity test_signin
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACKAGES = {  # package -> its test settings
    "kernel": "testproject.settings",
    "actor": "testproject.actor_settings",
    "identity": "testproject.identity_settings",
    "service": "testproject.service_settings",
    "geo": "testproject.geo_settings",
    "tracking": "testproject.tracking_settings",
    "assets": "testproject.assets_settings",
    "roster": "testproject.roster_settings",
    "pricing": "testproject.pricing_settings",
    "boq": "testproject.boq_settings",
    "versions": "testproject.versions_settings",
    "merging": "testproject.merging_settings",
    "proposals": "testproject.proposals_settings",
    "forks": "testproject.forks_settings",
    "links": "testproject.links_settings",
    "sharing": "testproject.sharing_settings",
    "approvals": "testproject.approvals_settings",
    "scoring": "testproject.scoring_settings",
    "credentials": "testproject.credentials_settings",
    "verification": "testproject.verification_settings",
    "tender": "testproject.tender_settings",
    "contracts": "testproject.contracts_settings",
    "documents": "testproject.documents_settings",
    "routing": "testproject.routing_settings",
    "schedules": "testproject.schedules_settings",
    "freight": "testproject.freight_settings",
    "customs": "testproject.customs_settings",
    "warehouse": "testproject.warehouse_settings",
    "settlement": "testproject.settlement_settings",
    "claims": "testproject.claims_settings",
    "contacts": "testproject.contacts_settings",
    "activities": "testproject.activities_settings",
    "cases": "testproject.cases_settings",
    "pipelines": "testproject.pipelines_settings",
    "positions": "testproject.positions_settings",
    "employment": "testproject.employment_settings",
    "skills": "testproject.skills_settings",
    "leave": "testproject.leave_settings",
    "attendance": "testproject.attendance_settings",
    "goals": "testproject.goals_settings",
    "appraisals": "testproject.appraisals_settings",
    "hiring": "testproject.hiring_settings",
    "training": "testproject.training_settings",
    "compensation": "testproject.compensation_settings",
    "payroll": "testproject.payroll_settings",
    "fx": "testproject.fx_settings",
    "rewards": "testproject.rewards_settings",
    "ballots": "testproject.ballots_settings",
    "academics": "testproject.academics_settings",
    "admissions": "testproject.admissions_settings",
    "enrolment": "testproject.enrolment_settings",
    "registers": "testproject.registers_settings",
    "gradebook": "testproject.gradebook_settings",
    "questions": "testproject.questions_settings",
    "quizzes": "testproject.quizzes_settings",
    "achievements": "testproject.achievements_settings",
    "courses": "testproject.courses_settings",
    "games": "testproject.games_settings",
    "leagues": "testproject.leagues_settings",
    "bookings": "testproject.bookings_settings",
    "rentals": "testproject.rentals_settings",
    "giving": "testproject.giving_settings",
    "cashcount": "testproject.cashcount_settings",
    "remittances": "testproject.remittances_settings",
    "groups": "testproject.groups_settings",
    "patients": "testproject.patients_settings",
    "visits": "testproject.visits_settings",
    "prescribing": "testproject.prescribing_settings",
    "labs": "testproject.labs_settings",
    "wards": "testproject.wards_settings",
    "theatre": "testproject.theatre_settings",
    "maternity": "testproject.maternity_settings",
    "immunisations": "testproject.immunisations_settings",
    "insurance": "testproject.insurance_settings",
    "sitelogs": "testproject.sitelogs_settings",
    "inspections": "testproject.inspections_settings",
    "incidents": "testproject.incidents_settings",
    "defects": "testproject.defects_settings",
    "tours": "testproject.tours_settings",
    "recipes": "testproject.recipes_settings",
    "kitchen": "testproject.kitchen_settings",
    "quotes": "testproject.quotes_settings",
    "lots": "testproject.lots_settings",
    "assays": "testproject.assays_settings",
    "trades": "testproject.trades_settings",
    "marking": "testproject.marking_settings",
    "passes": "testproject.passes_settings",
    "events": "testproject.events_settings",
    "fundraising": "testproject.fundraising_settings",
    "tasks": "testproject.tasks_settings",
    "projects": "testproject.projects_settings",
    "media": "testproject.media_settings",
    "pages": "testproject.pages_settings",
    "templates": "testproject.templates_settings",
    "ai": "testproject.ai_settings",
    "claude": "testproject.claude_settings",
    "gemini": "testproject.gemini_settings",
    "openai": "testproject.openai_settings",
    "search": "testproject.search_settings",
    "container": "testproject.container_settings",
    "authority": "testproject.authority_settings",
    "form": "testproject.form_settings",
    "notifications": "testproject.notifications_settings",
    "firebase_push": "testproject.firebase_push_settings",
    "smtp_mail": "testproject.smtp_mail_settings",
    "spacemail": "testproject.spacemail_settings",
    "nextsms": "testproject.nextsms_settings",
    "storage": "testproject.storage_settings",
    "local_disk": "testproject.local_disk_settings",
    "s3_store": "testproject.s3_store_settings",
    "payments": "testproject.payments_settings",
    "azampay": "testproject.azampay_settings",
    "finance": "testproject.finance_settings",
    "gateway": "testproject.gateway_settings",
    "selcom": "testproject.selcom_settings",
    "sonicpesa": "testproject.sonicpesa_settings",
    "dpo": "testproject.dpo_settings",
    "vodacom": "testproject.vodacom_settings",
    "testpay": "testproject.testpay_settings",
    "flutterwave": "testproject.flutterwave_settings",
    "paylink": "testproject.paylink_settings",
    "subscriptions": "testproject.subscriptions_settings",
    "billing": "testproject.billing_settings",
    "credit": "testproject.credit_settings",
    "pos": "testproject.pos_settings",
    "wallet": "testproject.wallet_settings",
    "engagement": "testproject.engagement_settings",
    "thread": "testproject.thread_settings",
    "realtime": "testproject.realtime_settings",
    "inventory": "testproject.inventory_settings",
    "surfacing": "testproject.surfacing_settings",
    "commerce": "testproject.commerce_settings",
    "promotions": "testproject.promotions_settings",
    "affiliates": "testproject.affiliates_settings",
    "analytics": "testproject.analytics_settings",
    "logistics": "testproject.logistics_settings",
    "http": "testproject.http_settings",
}


def run(package: str, labels: list[str]) -> int:
    tests = ROOT / "packages" / package / "tests"
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "tools"), str(tests), env.get("PYTHONPATH", "")])
    print(f"== {package}", flush=True)
    cmd = [sys.executable, "-m", "django", "test", f"--settings={PACKAGES[package]}", "--noinput",
           "--top-level-directory", str(tests), *(labels or [str(tests)])]
    return subprocess.run(cmd, env=env, cwd=ROOT).returncode


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] in PACKAGES:
        return run(args[0], args[1:])
    if args:
        return run("kernel", args)
    return max(run(p, []) for p in PACKAGES)


if __name__ == "__main__":
    sys.exit(main())
