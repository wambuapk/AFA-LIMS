"""Disposable training site. Never connect to an existing staff database."""

import os
import socket

from django.core.exceptions import ImproperlyConfigured

from .settings import *
from .settings import ALLOWED_HOSTS, BASE_DIR, DATABASES, MIDDLEWARE

DEMO_ONLY = True
DEMO_ROOT = BASE_DIR / ".local" / "role-demo"
if (
    DATABASES["default"]["NAME"] != "lims_role_demo"
    or not os.getenv("PGHOST", "").startswith("/tmp/afa-role-")
    or not os.getenv("DJANGO_SECRET_KEY")
):
    raise ImproperlyConfigured("Use scripts/role-demo for this isolated environment.")
pid = (DEMO_ROOT / "data/postmaster.pid").read_text().splitlines()
if len(pid) < 5 or pid[1] != str(DEMO_ROOT / "data") or pid[4] != os.getenv("PGHOST"):
    raise ImproperlyConfigured("Training cluster mismatch.")
ROOT_URLCONF = "edition.demo_urls"
MEDIA_ROOT = DEMO_ROOT / "private"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
SESSION_COOKIE_NAME = "afa_tour"
CSRF_COOKIE_NAME = "afa_tour_csrf"
SESSION_COOKIE_AGE = 900
MIDDLEWARE = ["edition.demo.Tour"] + [
    "edition.demo.DemoSession" if m == "django_otp.middleware.OTPMiddleware" else m
    for m in MIDDLEWARE
]
ALLOWED_HOSTS = [*ALLOWED_HOSTS]
PREVIEW_HOST = os.getenv("LIMS_PREVIEW_HOST") or os.getenv("CODEX_PREVIEW_HOST")
if PREVIEW_HOST:
    # The private preview can forward the request to the container's address.
    # Resolve the current machine on startup, keeping other hosts disallowed.
    ALLOWED_HOSTS.extend([PREVIEW_HOST, socket.gethostname()])
    try:
        ALLOWED_HOSTS.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except socket.gaierror:
        pass
    CSRF_TRUSTED_ORIGINS = ["https://" + PREVIEW_HOST]
