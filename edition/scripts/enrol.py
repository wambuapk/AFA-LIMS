"""Authorised first-account enrolment for an empty local installation only."""

import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import qrcode
from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice

from staff.identity import afa_email
from staff.models import Assignment, Role, Site, record

settings.OTP_TOTP_ISSUER = "AFA LIMS Local"
settings.OTP_TOTP_IMAGE = None
eat = ZoneInfo("Africa/Nairobi")
roles = {r.label: r for r in Role if r != Role.CLIENT}
site_name = "Malaba Laboratory"
root = Path(settings.BASE_DIR)


class Stop(Exception):
    pass


def check_empty(lock=False):
    # Refuse other databases, non-local servers, existing sites and repeat runs.
    with connection.cursor() as c:
        c.execute(
            "SELECT current_database(), host(inet_server_addr()), current_setting('data_directory')"
        )
        db, address, directory = c.fetchone()
        if (
            db != "lims"
            or address != ("127.0.0.1" if os.name == "nt" else None)
            or Path(directory).resolve() != root / ".local/data"
        ):
            raise Stop("This tool works only on the local development database.")
        if lock:
            c.execute("SET LOCAL lock_timeout = '4s'")
            c.execute("LOCK TABLE auth_user, staff_site IN SHARE ROW EXCLUSIVE MODE")
    if User.objects.exists() or Site.objects.exists():
        raise Stop(
            "An account or laboratory is already configured. Use the sign-in page or contact ICT. Nothing was changed."
        )
    for label in ("staff", "intake", "science", "catalogue", "otp_totp"):
        if any(
            model.objects.exists() for model in apps.get_app_config(label).get_models()
        ):
            raise Stop(
                "This installation has existing records. Contact ICT for enrolment."
            )


def deadline(text):
    try:
        moment = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=eat)
    except ValueError:
        raise Stop(
            "Use YYYY-MM-DD HH:MM for the approved expiry time in East Africa Time."
        )
    if moment <= timezone.now():
        raise Stop("The assignment must expire in the future.")
    return moment


def check_fields(values, authorised):
    if not authorised:
        raise Stop(
            "Only an authorised officer with documented approvals may complete setup."
        )
    if values.get("role") not in roles:
        raise Stop("Select your approved staff role.")
    for name in ("site", "grant"):
        ref = values.get(name, "").strip()
        if not ref or len(ref) > 160 or not ref.isprintable():
            raise Stop("Enter both approval references, up to 160 characters each.")
    name = values.get("username", "").strip()
    try:
        values["username"] = afa_email(name)
    except ValidationError as exc:
        raise Stop("Use your assigned @afa.go.ke email address.") from exc
    return deadline(values.get("expiry", ""))


def prepare(values, authorised, password, repeat):
    end = check_fields(values, authorised)
    user = User(
        username=values["username"],
        email=values["username"],
        is_staff=False,
        is_superuser=False,
    )
    try:
        user.full_clean(exclude=["password"])
        validate_password(password, user)
    except ValidationError as err:
        raise Stop(" ".join(err.messages))
    if password != repeat or not password.strip():
        raise Stop("Enter the same non-empty password twice.")
    user.set_password(password)
    device = TOTPDevice(user=user, name="Authenticator", confirmed=False)
    return user, device, end


@transaction.atomic
def save_account(pending, values, code):
    check_empty(lock=True)
    user, device, expiry = pending
    start = timezone.now()
    if start >= expiry:
        raise Stop("Your approval has expired. Contact the assignment owner.")
    if not re.fullmatch("[0-9]{6}", code):
        raise Stop("Enter the six digits displayed in your authenticator.")
    # All provisional inserts roll back together if the authenticator fails.
    user.save(force_insert=True)
    device.user = user
    device.save(force_insert=True)
    if not device.verify_token(code):
        raise Stop(
            "The code did not verify. No account saved. Check the phone clock and try the next code."
        )
    device.confirmed = True
    device.save(update_fields=["confirmed"])
    site = Site.objects.create(
        name=site_name, approval=values["site"].strip(), active=True
    )
    grant = Assignment.objects.create(
        user=user,
        site=site,
        role=roles[values["role"]],
        starts=start,
        ends=expiry,
        authority=values["grant"].strip(),
    )
    record(grant, site, "Local Malaba activation", site.approval)
    record(
        grant, user, "First staff account and authenticator confirmed", grant.authority
    )
    record(
        grant,
        grant,
        "Local assignment granted",
        grant.authority,
        starts=start.isoformat(),
        ends=expiry.isoformat(),
    )


def setup_window():
    import tkinter as tk
    from tkinter import messagebox, ttk

    from PIL import ImageTk

    window = tk.Tk()
    window.title("AFA LIMS  ·  First account")
    window.resizable(False, False)
    panel = ttk.Frame(window, padding=22)
    panel.grid(sticky="nsew")
    window.report_callback_exception = lambda *_: messagebox.showerror(
        "Setup interrupted",
        "Close setup and retry. Do not share passwords, codes or the QR image.",
    )
    fields = {}
    approval = tk.BooleanVar(value=False)

    def line(text, row, title=False):
        widget = ttk.Label(panel, text=text, wraplength=485, justify="left")
        if title:
            widget.configure(font=("Helvetica", 18, "bold"))
        widget.grid(row=row, column=0, columnspan=2, sticky="w", pady=5)

    def clear():
        for widget in panel.winfo_children():
            widget.destroy()

    def enrol(pending, values):
        clear()
        line("2 of 2    Connect your authenticator", 0, True)
        line(
            "In Google Authenticator tap + and scan the QR below. Keep it private. "
            "Do not save a screenshot. This step expires in five minutes.",
            1,
        )
        _user, device, end = pending
        qr = qrcode.QRCode(box_size=5, border=4)
        qr.add_data(device.config_url)
        image = ImageTk.PhotoImage(qr.make_image().get_image())
        picture = ttk.Label(panel, image=image)
        picture.image = image
        picture.grid(row=2, column=0, columnspan=2, pady=3)
        line(f"{site_name} · {values['role']} · until {end:%d %b %Y %H:%M} EAT", 3)
        ttk.Label(panel, text="Six-digit code").grid(row=4, column=0, sticky="w")
        token = ttk.Entry(panel, width=20, show="*")
        token.grid(row=4, column=1, sticky="e", pady=8)
        token.focus_set()
        attempts = 0

        def finish():
            nonlocal attempts
            code = token.get().strip()
            token.delete(0, "end")
            attempts += 1
            try:
                save_account(pending, values, code)
            except Stop as error:
                if attempts >= 5:
                    window.destroy()
                    print(
                        "Setup stopped. Delete the unconfirmed phone entry and restart setup."
                    )
                    return
                messagebox.showerror("Account not saved", str(error))
                return
            except DatabaseError:
                window.destroy()
                print(
                    "Could not confirm the save. Check the database and sign-in page before retrying."
                )
                return
            window.withdraw()
            messagebox.showinfo(
                "Account ready",
                "Wait for a NEW six-digit code. Sign in using "
                "your AFA email, local password and new code, then select your role.",
            )
            window.destroy()
            print(
                "Account ready. Open http://127.0.0.1:9020/sign-in/ and use the next authenticator code."
            )

        ttk.Button(panel, text="Cancel", command=window.destroy).grid(
            row=5, column=0, sticky="w"
        )
        ttk.Button(panel, text="Verify and create account", command=finish).grid(
            row=5, column=1, sticky="e"
        )
        window.after(300000, window.destroy)

    def proceed():
        values = {
            k: fields[k].get() for k in ("username", "role", "expiry", "site", "grant")
        }
        try:
            pending = prepare(
                values, approval.get(), fields["password"].get(), fields["repeat"].get()
            )
        except Stop as error:
            messagebox.showerror("Check your details", str(error))
            return
        for name in ("password", "repeat"):
            fields[name].delete(0, "end")
        enrol(pending, values)

    line(f"1 of 2    {site_name}", 0, True)
    line(
        "Local development only. Use your assigned AFA email and a new local password. "
        "Keep production details out of this installation.",
        1,
    )
    for row, (key, label) in enumerate(
        [
            ("username", "AFA email"),
            ("password", "New local password"),
            ("repeat", "Repeat password"),
            ("role", "Approved role"),
            ("expiry", "Expiry in EAT"),
            ("site", "Site approval reference"),
            ("grant", "Role approval reference"),
        ],
        2,
    ):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12))
        if key == "role":
            field = ttk.Combobox(panel, values=list(roles), state="readonly", width=29)
        else:
            field = ttk.Entry(
                panel, width=31, show="*" if key in ("password", "repeat") else ""
            )
        fields[key] = field
        field.grid(row=row, column=1, sticky="ew", pady=4)
    line(
        "Use YYYY-MM-DD HH:MM in East Africa Time. Access starts now. "
        "Use genuine local approval references only. No laboratory services will be enabled.",
        9,
    )
    ttk.Checkbutton(
        panel,
        text="I am authorised to activate Malaba locally and hold this role.",
        variable=approval,
    ).grid(row=10, column=0, columnspan=2, sticky="w", pady=12)
    ttk.Button(panel, text="Cancel", command=window.destroy).grid(
        row=11, column=0, sticky="w"
    )
    ttk.Button(panel, text="Set up Google Authenticator", command=proceed).grid(
        row=11, column=1, sticky="e"
    )
    fields["username"].focus_set()
    window.lift()
    window.mainloop()


def enrol(check_only=False):
    try:
        with transaction.atomic():
            check_empty(lock=True)
        if check_only:
            for check in (
                lambda: check_fields({}, False),
                lambda: check_fields({}, True),
                lambda: deadline(""),
            ):
                try:
                    check()
                except Stop:
                    continue
                sys.exit("Validation failed to reject incomplete details.")
            print("Local database, empty installation and validation checks passed.")
            return
        setup_window()
    except Stop as error:
        sys.exit(str(error))
    except ImportError:
        sys.exit(
            "Install the Tk interface for your Python 3.12 distribution before enrolment."
        )
    except DatabaseError:
        sys.exit(
            "Cannot open the local database. Keep LIMS running in the original terminal."
        )
