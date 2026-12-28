"""Operational signals have no path, query, user, address, body or exception text."""

import hmac
import logging
import secrets
import time
from datetime import timedelta
from hashlib import sha256

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, connection, transaction
from django.db.models import F
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_safe

from .models import LoginWindow

log = logging.getLogger("lims.ops")
WINDOW = 300


def consume(kind, value, limit, now):
    epoch = int(now.timestamp())
    start = epoch - epoch % WINDOW
    token = hmac.new(
        settings.SECRET_KEY.encode(), f"{start}/{kind}/{value}".encode(), sha256
    ).hexdigest()
    with transaction.atomic():
        LoginWindow.objects.get_or_create(
            bucket=token,
            defaults={"expires": now + timedelta(seconds=WINDOW - (epoch - start))},
        )
        return (
            LoginWindow.objects.filter(bucket=token, attempts__lt=limit).update(
                attempts=F("attempts") + 1
            )
            == 1
        )


def throttle(request):
    now = timezone.now()
    LoginWindow.objects.filter(expires__lte=now).delete()
    # Only the direct peer is trusted. Never count arbitrary forwarded addresses.
    if consume("peer", request.META.get("REMOTE_ADDR", ""), 30, now):
        username = request.POST.get("username", "").strip().casefold()[:254]
        if not username or consume("account", username, 8, now):
            return None
    response = render(request, "throttled.html", status=429)
    response["Retry-After"] = str(WINDOW - int(now.timestamp()) % WINDOW)
    return response


class Operations:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        request.trace = secrets.token_hex(8)
        response = self.get_response(request)
        elapsed = round((time.perf_counter() - start) * 1000)
        response["X-Request-ID"] = request.trace
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive, nosnippet"
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if response.status_code >= 400:
            add_never_cache_headers(response)
        name = getattr(request.resolver_match, "url_name", None) or "unknown"
        severity = (
            logging.ERROR
            if response.status_code >= 500
            else logging.WARNING
            if response.status_code == 429 or elapsed >= 1500
            else logging.INFO
        )
        log.log(
            severity,
            "http %s %d %d %s",
            name,
            response.status_code,
            elapsed,
            request.trace,
        )
        return response

    def process_exception(self, request, exception):
        from django.http import Http404

        if not isinstance(exception, (PermissionDenied, Http404)):
            log.error("exception %s %s", type(exception).__name__, request.trace)


class EndpointAccess:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        name = request.resolver_match.url_name
        if request.method not in ("GET", "HEAD", "POST"):
            return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
        if name in settings.ANONYMOUS_PAGES:
            if name == "login" and request.method == "POST":
                try:
                    return throttle(request)
                except DatabaseError:
                    from .views import failure

                    return failure(request)
            if name != "login" and request.method == "POST":
                return HttpResponseNotAllowed(["GET", "HEAD"])
            return None
        if name == "logout" and request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not request.user.is_authenticated or not request.user.is_verified():
            return redirect("login")
        if name == "account" and request.method == "POST":
            now = timezone.now()
            if not consume("password", str(request.user.pk), 8, now):
                response = render(request, "throttled.html", status=429)
                response["Retry-After"] = str(WINDOW - int(now.timestamp()) % WINDOW)
                return response
        if name not in ("switch", "logout") and not getattr(
            view, "assignment_required", False
        ):
            raise PermissionDenied
        return None


@require_safe
def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM staff_loginwindow LIMIT 1")
        return HttpResponse("ready\n", content_type="text/plain")
    except DatabaseError:
        return HttpResponse("unavailable\n", status=503, content_type="text/plain")


@require_safe
def robots(request):
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")
