"""Local workspace. Preserve the existing schema and policy checks."""

from copy import deepcopy

from config.settings import *
from config.settings import ANONYMOUS_PAGES as COMMON_PUBLIC_PAGES
from config.settings import BASE_DIR, STATICFILES_DIRS, TEMPLATES

ROOT_URLCONF = "edition.urls"
STATICFILES_DIRS = [BASE_DIR / "edition/static", *STATICFILES_DIRS]
TEMPLATES = deepcopy(TEMPLATES)
TEMPLATES[0]["DIRS"].insert(0, BASE_DIR / "edition/templates")
TEMPLATES[0]["OPTIONS"]["context_processors"].append("edition.views.navigation")

SESSION_COOKIE_NAME = "malaba_lims_session"
CSRF_COOKIE_NAME = "malaba_lims_csrf"
TEMPLATES[0]["OPTIONS"]["libraries"] = {"journey": "edition.journey"}
ANONYMOUS_PAGES = COMMON_PUBLIC_PAGES | {"welcome"}

NOTIFICATION_SOURCE = "edition.alerts.for_assignment"
