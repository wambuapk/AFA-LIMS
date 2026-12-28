"""Local acceptance environment, no external delivery or shared staff sessions."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .settings import *
from .settings import BASE_DIR, DATABASES

STAGE_ROOT = BASE_DIR / ".local/staging"
if (
    DATABASES["default"]["NAME"] != "lims_stage"
    or not Path(os.environ.get("PGHOST", "")).is_absolute()
    or not os.getenv("DJANGO_SECRET_KEY")
):
    raise ImproperlyConfigured(
        "Use scripts/stage for the isolated staging environment."
    )
MEDIA_ROOT = STAGE_ROOT / "private"
SESSION_COOKIE_NAME = "lims_stage_session"
CSRF_COOKIE_NAME = "lims_stage_csrf"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
