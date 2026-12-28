from functools import wraps

from django.contrib.sessions.middleware import SessionMiddleware
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.cache import add_never_cache_headers, patch_vary_headers

from .models import Assignment, Role, record


class BlockedOperation(Exception):
    """An authenticated action that must roll back but leave an audit event."""

    def __init__(self, target, action, reason, **details):
        super().__init__(action)
        self.target, self.action, self.reason = target, action, reason
        self.details = details


class Workstation:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        add_never_cache_headers(response)
        response["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response


def navigation(request):
    return {"active": getattr(request, "assignment", None)}


def restricted(*roles):
    def decorate(view):
        @wraps(view)
        def check(request, *args, **kwargs):
            a = None
            try:
                if not request.user.is_authenticated or not request.user.is_verified():
                    return redirect("login")
                with transaction.atomic():
                    grants = Assignment.available(request.user)
                    if request.method == "POST":
                        grants = grants.select_for_update(of=("self", "site"))
                    a = grants.filter(pk=request.session.get("assignment")).first()
                    if not a or (roles and a.role not in roles):
                        raise PermissionDenied
                    if a.role == Role.CLIENT:
                        from .models import Activation

                        if not Activation.permits(a.site, "client"):
                            raise PermissionDenied
                    if request.method == "POST" and request.POST.get("context") != str(
                        a.pk
                    ):
                        raise PermissionDenied
                    request.assignment = a
                    return view(request, *args, **kwargs)
            except (PermissionDenied, Http404):
                if (
                    a
                    and request.method == "POST"
                    and request.resolver_match.url_name == "worksheet"
                ):
                    # Keep the original denial and do not reveal whether the worksheet exists.
                    record(
                        a,
                        a,
                        "Worksheet submission denied",
                        "Assignment, worksheet or authorisation check failed",
                    )
                raise
            except BlockedOperation as incident:
                # The failed operation has left its atomic block. Saving inside it
                # would lose the alert on rollback.
                event = record(
                    request.assignment,
                    incident.target,
                    incident.action,
                    incident.reason,
                    route=request.resolver_match.url_name,
                    **incident.details,
                )
                return render(
                    request,
                    "blocked_operation.html",
                    {"event_id": event.pk},
                    status=409,
                )
            except DatabaseError:
                from .views import failure

                return failure(request)

        check.assignment_required = True
        return check

    return decorate


R = Role


class WorkstationSessions(SessionMiddleware):
    """Background badge refreshes must not extend idle login time or overwrite a session."""

    def process_response(self, request, response):
        if (
            getattr(getattr(request, "resolver_match", None), "url_name", None)
            == "notification_count"
        ):
            patch_vary_headers(response, ["Cookie"])
            return response
        return super().process_response(request, response)
