"""Supervised credential recovery for non-privileged single-site assignments."""

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import SetPasswordForm
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django_otp.plugins.otp_totp.models import TOTPDevice

from staff.access import R, restricted
from staff.models import Assignment, record
from staff.operations import consume


class AssistedReset(SetPasswordForm):
    authority = forms.CharField(label="Identity check reference", max_length=160)
    token = forms.RegexField(
        label="Account holder’s authenticator code",
        regex=r"^[0-9]{6}$",
        widget=forms.PasswordInput(
            attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}
        ),
    )
    field_order = ("authority", "token", "new_password1", "new_password2")


@sensitive_post_parameters()
@restricted(R.ICT)
def recovery(request, pk):
    if getattr(settings, "DEMO_ONLY", False):
        raise PermissionDenied
    if not 0 < pk <= 2**63 - 1:
        raise Http404
    a = request.assignment
    now = timezone.now()
    active = Assignment.objects.filter(ends__gt=now, revoked=False)
    grants = (
        active.filter(
            site=a.site,
            starts__lte=now,
            user__is_active=True,
            user__is_staff=False,
            user__is_superuser=False,
            authority__regex=r"\S",
        )
        .exclude(user=a.user)
        .exclude(role__in=[R.ICT, R.CLIENT])
        .select_related("user")
    )
    if request.method == "POST":
        grants = grants.select_for_update()
    target = get_object_or_404(grants, pk=pk)
    other = active.filter(user=target.user)
    if (
        other.exclude(site=a.site).exists()
        or other.filter(role__in=[R.ICT, R.CLIENT]).exists()
    ):
        raise PermissionDenied
    form = AssistedReset(
        target.user, request.POST if request.method == "POST" else None
    )
    if request.method == "POST":
        if not consume("assisted-reset", str(target.user_id), 5, now):
            return render(request, "throttled.html", status=429)
        if form.is_valid():
            devices = TOTPDevice.objects.select_for_update().filter(
                user=target.user, confirmed=True
            )
            if any(d.verify_token(form.cleaned_data["token"]) for d in devices):
                form.save()
                record(
                    a,
                    target,
                    "Supervised password reset",
                    form.cleaned_data["authority"],
                )
                messages.success(
                    request, "Password changed. The account holder must sign in again."
                )
                return redirect("controls")
            form.add_error("token", "The account holder’s code could not be verified.")
            record(a, target, "Supervised reset verification failed")
    return render(request, "recovery.html", {"form": form, "target": target})
