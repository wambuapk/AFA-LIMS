from django import forms
from django.contrib import auth
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect, render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from django_otp import login as verify_session
from django_otp.plugins.otp_totp.models import TOTPDevice

from .access import R, restricted
from .identity import afa_email
from .models import Assignment, record


class EmailLogin(AuthenticationForm):
    username = forms.EmailField(
        label="AFA email",
        widget=forms.EmailInput(
            attrs={
                "autocomplete": "username",
                "placeholder": "name@afa.go.ke",
                "autocapitalize": "none",
            }
        ),
    )

    def clean_username(self):
        return afa_email(self.cleaned_data["username"])

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.email.lower() != self.cleaned_data["username"]:
            raise self.get_invalid_login_error()


class Login(EmailLogin):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.pop("autofocus", None)

    token = forms.CharField(
        label="Authenticator code",
        widget=forms.PasswordInput(
            attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}
        ),
        max_length=8,
    )

    def clean(self):
        data = super().clean()
        if self.user_cache and "token" in data:
            with transaction.atomic():
                for device in TOTPDevice.objects.select_for_update().filter(
                    user=self.user_cache, confirmed=True
                ):
                    if device.verify_token(data["token"]):
                        self.device = device
                        break
            if not hasattr(self, "device"):
                raise self.get_invalid_login_error()
        return data


def choose_home(request):
    with transaction.atomic():
        options = list(
            Assignment.available(request.user).select_for_update(of=("self", "site"))[
                :2
            ]
        )
        if len(options) == 1:
            assignment = options[0]
            record(assignment, assignment, "Assignment selected")
            request.session["assignment"] = assignment.pk
            return redirect("home")
    return redirect("switch")


@sensitive_post_parameters()
def login(request):
    if request.user.is_authenticated and request.user.is_verified():
        return redirect("home" if request.session.get("assignment") else "switch")
    form = Login(request, data=request.POST if request.method == "POST" else None)
    if form.is_valid():
        auth.login(request, form.get_user())
        verify_session(request, form.device)
        return choose_home(request)
    return render(request, "login.html", {"form": form})


@require_POST
def logout(request):
    auth.logout(request)
    response = redirect("login")
    response["Clear-Site-Data"] = '"cache", "storage"'
    return response


def switch(request):
    if not request.user.is_authenticated or not request.user.is_verified():
        return redirect("login")
    options = Assignment.available(request.user)
    if request.method == "POST":
        with transaction.atomic():
            choice = request.POST.get("assignment", "")
            if not choice.isdecimal() or len(choice) > 18:
                raise PermissionDenied
            a = options.select_for_update().filter(pk=choice).first()
            if not a:
                raise PermissionDenied
            record(a, a, "Assignment selected")
            request.session.pop("_messages", None)
            request.session.cycle_key()
            rotate_token(request)
            request.session["assignment"] = a.pk
        return redirect("home")
    return render(request, "switch.html", {"options": options})


@restricted()
def home(request):
    if request.assignment.role == "client":
        return redirect("portal")
    from intake.views import dashboard

    return dashboard(request)


def failure(request, *args, **kwargs):
    from django.http import HttpResponse
    from django.template.loader import get_template

    return HttpResponse(get_template("unavailable.html").render(), status=503)


@sensitive_post_parameters()
@restricted()
def account(request):
    from django.contrib import messages
    from django.contrib.auth.forms import PasswordChangeForm

    from .models import Event

    a = request.assignment
    form = PasswordChangeForm(request.user)
    if request.method == "POST":
        if request.POST.get("action") == "retire":
            Assignment.objects.select_for_update().get(pk=a.pk)
            if not Event.objects.filter(
                assignment=a, action="Account closure review requested"
            ).exists():
                record(a, a, "Account closure review requested")
            messages.success(
                request,
                "Request recorded for ICT review. Your account remains active pending review.",
            )
            return redirect("account")
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            form.save()
            record(a, a, "Password changed")
            auth.update_session_auth_hash(request, request.user)
            messages.success(
                request, "Password updated. Other sessions will require sign-in."
            )
            return redirect("account")
    return render(request, "account.html", {"form": form})


@restricted(R.ICT)
def requests(request):
    from .models import Event

    a = request.assignment
    rows = (
        Event.objects.filter(site=a.site, action="Account closure review requested")
        .select_related("actor")
        .order_by("-at")
    )
    record(a, a, "Account closure requests viewed")
    return render(request, "account_requests.html", {"rows": rows})


def server_error(request):
    import sys

    from django.db import DatabaseError
    from django.http import HttpResponse
    from django.template.loader import get_template

    if isinstance(sys.exc_info()[1], DatabaseError):
        return failure(request)
    content = get_template("500.html").render({"trace": getattr(request, "trace", "")})
    return HttpResponse(content, status=500)
