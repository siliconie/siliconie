"""Every framework package installed together: for tools that look at the whole framework."""
from .form_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.service", "siliconie.notifications", "siliconie.firebase_push",
                  "siliconie.smtp_mail", "siliconie.spacemail", "siliconie.nextsms",
                  "siliconie.local_disk", "siliconie.s3_store", "siliconie.payments",
                  "siliconie.azampay", "siliconie.finance", "siliconie.gateway", "siliconie.selcom", "siliconie.sonicpesa", "siliconie.dpo",
                  "siliconie.vodacom", "siliconie.testpay", "siliconie.flutterwave", "siliconie.paylink",
                  "siliconie.subscriptions",
                  "siliconie.billing", "siliconie.engagement", "siliconie.thread", "siliconie.http",
                  "siliconie.realtime", "siliconie.inventory", "siliconie.geo", "siliconie.tracking",
                  "siliconie.assets", "siliconie.roster", "siliconie.pricing", "siliconie.documents",
                  "siliconie.routing", "siliconie.settlement", "siliconie.claims", "siliconie.schedules",
                  "siliconie.freight", "siliconie.customs", "siliconie.warehouse", "siliconie.surfacing",
                  "siliconie.commerce", "siliconie.promotions", "siliconie.affiliates", "siliconie.analytics",
                  "siliconie.logistics", "siliconie.boq", "siliconie.versions", "siliconie.merging",
                  "siliconie.proposals", "siliconie.forks", "siliconie.links", "siliconie.sharing", "siliconie.credit", "siliconie.pos", "siliconie.wallet",
                  "siliconie.approvals", "siliconie.scoring", "siliconie.credentials", "siliconie.verification", "siliconie.contacts", "siliconie.activities", "siliconie.cases", "siliconie.pipelines", "siliconie.positions", "siliconie.employment", "siliconie.skills", "siliconie.leave", "siliconie.attendance", "siliconie.goals", "siliconie.appraisals", "siliconie.hiring", "siliconie.training", "siliconie.compensation", "siliconie.payroll", "siliconie.fx", "siliconie.rewards", "siliconie.search", "siliconie.ballots", "siliconie.passes", "siliconie.events", "siliconie.fundraising", "siliconie.tasks", "siliconie.projects", "siliconie.media", "siliconie.pages", "siliconie.templates", "siliconie.ai", "siliconie.claude", "siliconie.gemini", "siliconie.openai", "siliconie.academics", "siliconie.admissions", "siliconie.enrolment", "siliconie.registers", "siliconie.gradebook", "siliconie.questions", "siliconie.quizzes", "siliconie.achievements", "siliconie.courses", "siliconie.games", "siliconie.leagues", "siliconie.bookings", "siliconie.rentals", "siliconie.giving", "siliconie.cashcount", "siliconie.remittances", "siliconie.groups", "siliconie.tours", "siliconie.recipes", "siliconie.kitchen", "siliconie.quotes", "siliconie.lots", "siliconie.assays", "siliconie.trades", "siliconie.marking", "siliconie.patients", "siliconie.visits", "siliconie.prescribing", "siliconie.labs", "siliconie.wards", "siliconie.theatre", "siliconie.maternity", "siliconie.immunisations", "siliconie.insurance", "siliconie.sitelogs", "siliconie.inspections", "siliconie.incidents", "siliconie.defects",
                  "siliconie.tender", "siliconie.contracts"]  # noqa: F405
