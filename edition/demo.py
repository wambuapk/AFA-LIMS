"""Isolated, password-only examples. No demo backend is loaded by staff settings."""

import json
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib import auth
from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, transaction
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters

from staff.models import Assignment, Role, Site
from staff.views import EmailLogin, choose_home

if not getattr(settings, "DEMO_ONLY", False):
    raise ImproperlyConfigured(
        "The training module cannot run in a staff installation."
    )

ROLES = {
    "analyst": Role.ANALYST,
    "supervisor": Role.SUPERVISOR,
    "director": Role.MANAGER,
    "ict": Role.ICT,
}


def passwords():
    return json.loads((settings.DEMO_ROOT / "examples.key").read_text())


@transaction.atomic
def install():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT current_database(),current_setting('data_directory'),inet_server_addr()"
        )
        if cursor.fetchone() != (
            "lims_role_demo",
            str(settings.DEMO_ROOT / "data"),
            None,
        ):
            raise ImproperlyConfigured("Not the isolated training database.")
    keys = settings.DEMO_ROOT / "examples.key"
    if not keys.exists():
        with keys.open("x") as f:
            json.dump(
                {f"demo.{name}@afa.go.ke": secrets.token_urlsafe(10) for name in ROLES},
                f,
            )
    credentials = passwords()
    site, _ = Site.objects.get_or_create(
        name="Malaba Laboratory", defaults={"approval": "Training only", "active": True}
    )
    for name, role in ROLES.items():
        address = f"demo.{name}@afa.go.ke"
        user, created = User.objects.get_or_create(
            username=address, defaults={"email": address}
        )
        if created or not user.check_password(credentials[address]):
            user.set_password(credentials[address])
            user.save(update_fields=["password"])
        now = timezone.now()
        if not Assignment.available(user).filter(site=site, role=role).exists():
            Assignment.objects.create(
                user=user,
                role=role,
                site=site,
                authority="Preview only",
                starts=now,
                ends=now + timedelta(days=30),
            )


class DemoSession:
    """Only the four generated identities can use this separate training site."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            user.is_verified = lambda: (
                user.username in passwords() and user.email == user.username
            )
        response = self.get_response(request)
        # Demo identities are shared. Never query the shared event table for their history.
        a = getattr(request, "assignment", None)
        route = getattr(request.resolver_match, "url_name", "")
        actions = {
            "home": "Workspace opened",
            "insights": "Analytics viewed",
            "archive": "Scheduled reports opened",
            "controls": "ICT controls opened",
            "lab_work": "Lab work opened",
            "iso_register": "Quality Reviews opened",
            "register_guide": "Forms and registers opened",
            "workflow": "Workflow viewed",
        }
        conflict = route in ("lab_work", "draft_editor") and response.status_code == 409
        if a and (
            conflict
            or (
                route in actions
                and request.method == "GET"
                and response.status_code == 200
            )
        ):
            key = f"audit_{a.pk}"
            request.session[key] = [
                {
                    "at": timezone.localtime().strftime("%d %b %Y, %H:%M EAT"),
                    "action": "Stale submission blocked"
                    if conflict
                    else actions[route],
                    "alert": conflict,
                    "role": a.get_role_display(),
                },
                *request.session.get(key, [])[:99],
            ]
        return response

    def process_view(self, request, view, args, kwargs):
        if request.method == "POST" and request.resolver_match.url_name not in (
            "login",
            "logout",
            "controls",
            "lab_work",
            "notifications",
            "iso_register",
            "disposal",
            "draft_editor",
            "switch",
        ):
            return HttpResponseNotAllowed(["GET", "HEAD"])
        return None


@sensitive_post_parameters()
def login(request):
    if request.user.is_authenticated:
        return redirect("home")
    keys = passwords()
    form = EmailLogin(request, data=request.POST if request.method == "POST" else None)
    if form.is_valid() and form.get_user().username in keys:
        auth.login(request, form.get_user())
        return choose_home(request)
    choices = [
        (label.title(), email, keys[email])
        for label in ROLES
        for email in [f"demo.{label}@afa.go.ke"]
    ]
    return render(request, "demo_login.html", {"form": form, "examples": choices})


class Tour:
    """Preserve the existing static preview at the root, outside staff sessions."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info not in ("/", "/revision"):
            # Some preview relays replace Host and preserve the browser host
            # separately. Only use the exact, configured public name.
            if settings.PREVIEW_HOST and (
                request.META.get("HTTP_X_FORWARDED_HOST") == settings.PREVIEW_HOST
            ):
                request.META["HTTP_HOST"] = settings.PREVIEW_HOST
            return self.get_response(request)
        if request.method not in ("GET", "HEAD"):
            return HttpResponseNotAllowed(["GET", "HEAD"])
        from .scripts.preview import snapshot

        revision, html, packed = snapshot(role_demo=True)
        if request.path_info == "/revision":
            response = HttpResponse(revision, content_type="text/plain")
        else:
            tag = 'W/"' + revision.decode() + '"'
            if request.headers.get("If-None-Match") == tag:
                response = HttpResponse(status=304)
            else:
                response = HttpResponse(html)
                if "gzip" in request.headers.get("Accept-Encoding", ""):
                    response.content = packed
                    response["Content-Encoding"] = "gzip"
            response["ETag"] = tag
            response["Vary"] = "Accept-Encoding"
        response["Cache-Control"] = "private, no-cache"
        response["Referrer-Policy"] = "no-referrer"
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        return response
