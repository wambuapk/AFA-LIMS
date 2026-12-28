"""Empty-schema regression suite for the edition URL and template configuration."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.template.loader import get_template
from django.test import Client, TestCase, override_settings
from django.urls import URLResolver, get_resolver, reverse
from django.utils import timezone

from edition.audit_checks import AuditTrailTests  # noqa: F401 - included in this suite
from edition.urls import urlpatterns
from edition.views import LabelForm
from intake.urls import urlpatterns as intake_routes
from staff import tests as legacy
from staff.models import Event, LoginWindow, Role
from staff.operations import consume


class Workspace(legacy.EmptyDatabase):
    def test_signin_and_no_store(self):
        login = reverse("login")
        self.assertEqual(login, "/sign-in/")
        response = self.client.get(login)
        self.assertContains(response, "Malaba Laboratory")
        self.assertContains(response, "Authenticator code")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(self.client.post(login, {}), "Check your entries")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(Client(enforce_csrf_checks=True).post(login).status_code, 403)
        self.assertEqual(self.client.get("/sign-out/").status_code, 405)

    def test_public_workspace(self):
        with self.assertNumQueries(0):
            response = self.client.get("/")
        self.assertContains(response, "Laboratory overview")
        self.assertContains(response, 'href="#staff"')
        for role in Role:
            self.assertContains(
                response, f'data-role="{role.value}"', count=int(role != Role.CLIENT)
            )
        self.assertContains(response, "Staff sign in")
        self.assertNotContains(response, "Authenticator code")
        self.assertNotContains(response, "csrfmiddlewaretoken")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(User.objects.exists())
        self.assertFalse(Event.objects.exists())

    def test_qa_guide_is_advisory_and_distinguishes_both_tracks(self):
        from edition.qa_roles import QA_TRACKS

        with self.assertNumQueries(0):
            response = self.client.get("/")
        self.assertContains(response, 'data-proposal="', count=11)
        for code, _, profiles in QA_TRACKS:
            expected = range(9, 4, -1) if code == "A" else range(8, 2, -1)
            self.assertEqual([p.grade for p in profiles], list(expected))
            for profile in profiles:
                self.assertContains(
                    response, f"<h4>{profile.designation}</h4>", count=1
                )
                self.assertIn(
                    profile.role,
                    {Role.RECEPTION, Role.ANALYST, Role.MANAGER, Role.SUPERVISOR},
                )
        self.assertFalse(User.objects.exists())
        self.assertFalse(Event.objects.exists())

    def test_anonymous_denied(self):
        for url in [*urlpatterns, *intake_routes]:
            name = getattr(url, "name", None)
            if not name or name in (
                "welcome",
                "login",
                "logout",
                "help",
                "legal",
                "robots",
                "ready",
            ):
                continue
            endpoint = (
                "/"
                + ("intake/" if url in intake_routes else "")
                + str(url.pattern)
                .replace("<int:pk>", "0")
                .replace("<slug:key>", "equipment")
                .replace("<uuid:pk>", "00000000-0000-0000-0000-000000000000")
            )
            response = (
                self.client.post
                if name in ("label", "submit", "publish", "reply")
                else self.client.get
            )(endpoint)
            self.assertRedirects(
                response,
                reverse("login"),
                fetch_redirect_response=False,
                msg_prefix=name,
            )
        self.assertFalse(Event.objects.exists())

    def test_templates_and_roles(self):
        for template in (settings.BASE_DIR / "edition" / "templates").glob("*.html"):
            get_template(template.name)
        self.assertFalse(LabelForm({}).is_valid())
        self.assertEqual(self.client.get("/help/").status_code, 200)
        self.assertFalse(Event.objects.exists())


def endpoints(patterns):
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            yield from endpoints(pattern.url_patterns)
        else:
            yield pattern


class OperationalChecks(TestCase):
    def test_all_routes_classified(self):
        public = {"welcome", "help", "legal", "robots", "login", "ready"}
        self.assertEqual(settings.ANONYMOUS_PAGES, public)
        names = set()
        for endpoint in endpoints(get_resolver().url_patterns):
            name = endpoint.name
            self.assertTrue(name)
            self.assertNotIn(name, names)
            names.add(name)
            if name not in public | {"switch", "logout"}:
                self.assertTrue(
                    getattr(endpoint.callback, "assignment_required", False), name
                )
            kwargs = {
                key: (
                    "00000000-0000-0000-0000-000000000000"
                    if key == "pk" and "<uuid:" in str(endpoint.pattern)
                    else 0
                )
                for key in endpoint.pattern.converters
            }
            address = reverse(name, kwargs=kwargs)
            for method in ("get", "post"):
                with self.subTest(route=name, verb=method):
                    response = getattr(self.client, method)(address)
                    if name in public:
                        self.assertEqual(
                            response.status_code,
                            405 if method == "post" and name != "login" else 200,
                        )
                    elif name == "logout" and method == "get":
                        self.assertEqual(response.status_code, 405)
                    else:
                        self.assertRedirects(
                            response, reverse("login"), fetch_redirect_response=False
                        )
                    self.assertIn("noindex", response["X-Robots-Tag"])
                    self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(Event.objects.exists())
        self.assertEqual(self.client.put("/sign-in/").status_code, 405)

    def test_no_index_or_public_metadata(self):
        self.assertEqual(
            self.client.get("/robots.txt").content, b"User-agent: *\nDisallow: /\n"
        )
        self.assertContains(self.client.get("/"), 'name="robots"')
        self.assertNotContains(self.client.get("/"), "application/ld+json")
        self.assertContains(
            self.client.get("/sitemap.xml"), "Page unavailable", status_code=404
        )
        self.assertContains(self.client.get("/privacy/"), "Cookies and diagnostics")

    def test_window_expiry(self):
        now = timezone.now()
        self.assertTrue(consume("peer", "", 1, now))
        self.assertFalse(consume("peer", "", 1, now))
        self.assertTrue(consume("peer", "", 1, now + timedelta(minutes=5)))
        self.assertEqual(LoginWindow.objects.count(), 2)

    def test_sign_in_throttle_without_credentials(self):
        # A run spanning the fixed window boundary can touch two windows.
        for _ in range(61):
            result = self.client.post("/sign-in/", {})
            if result.status_code == 429:
                break
            self.assertEqual(result.status_code, 200)
        self.assertContains(result, "Sign-in paused", status_code=429)
        self.assertTrue(1 <= int(result["Retry-After"]) <= 300)
        self.assertEqual(self.client.get("/health/ready/").status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_private_diagnostics(self):
        with self.assertLogs("lims.ops", level="INFO") as logs:
            response = self.client.get("/sign-in/?next=/account/")
        message = " ".join(logs.output)
        self.assertNotIn("next", message)
        self.assertNotIn("account", message)
        self.assertNotIn("127.0.0.1", message)
        self.assertIn(response["X-Request-ID"], message)
        self.assertEqual(self.client.get("/health/ready/").content, b"ready\n")

    @override_settings(
        ROOT_URLCONF="edition.failure_checks", ANONYMOUS_PAGES={"failure"}
    )
    def test_safe_error_reference(self):
        response = Client(raise_request_exception=False).get("/failure/")
        self.assertContains(response, "Request reference", status_code=500)
        self.assertContains(response, response["X-Request-ID"], status_code=500)
        self.assertNotContains(response, "RuntimeError", status_code=500)

    def test_recovery_configuration(self):
        from django.core.management import get_commands

        self.assertIn("changepassword", get_commands())
        self.assertTrue(settings.AUTH_PASSWORD_VALIDATORS)
        self.assertEqual(self.client.get("/account/").status_code, 302)
        self.assertEqual(self.client.post("/account/requests/").status_code, 302)


class ReportingRules(TestCase):
    def test_afa_addresses_only(self):
        from django.core.exceptions import ValidationError

        from staff.identity import afa_email
        from staff.views import Login

        self.assertEqual(
            afa_email(" Demo.Analyst@AFA.GO.KE "), "demo.analyst@afa.go.ke"
        )
        for invalid in (
            "demo.analyst",
            "demo@afa.go.ke.invalid",
            "demo@sub.afa.go.ke",
            "demo@@afa.go.ke",
            "demo@afa.go.ke.",
            "demo@аfa.go.ke",
            "demo@example.org",
        ):
            with self.assertRaises(ValidationError):
                afa_email(invalid)
        self.assertIn("token", Login().fields)
        self.assertIn("django_otp.middleware.OTPMiddleware", settings.MIDDLEWARE)
        self.assertFalse(getattr(settings, "DEMO_ONLY", False))
        self.assertEqual(self.client.get("/demo/").status_code, 404)

    def test_weekend_and_nairobi_cutoff(self):
        from datetime import UTC, date, datetime

        from staff.reporting import latest, missing, upcoming

        at = datetime(2026, 7, 6, 3, tzinfo=UTC)
        mon = date(2026, 7, 6)
        fri = date(2026, 7, 3)
        self.assertEqual(latest("daily", at - timedelta(seconds=1)), fri)
        self.assertEqual(upcoming("daily", at - timedelta(days=1)), mon)
        self.assertEqual(list(missing("daily", None, at)), [(fri, mon)])
        self.assertEqual(list(missing("weekly", None, at)), [(date(2026, 6, 29), mon)])
        self.assertEqual(list(missing("daily", mon, at)), [])
        self.assertEqual(
            list(missing("daily", fri, at + timedelta(days=1))),
            [(fri, mon), (mon, date(2026, 7, 7))],
        )

    def test_financial_calendar(self):
        from datetime import date

        from staff.reporting import due, latest, missing, upcoming

        july = date(2026, 7, 1)
        for kind, start in {
            "monthly": date(2026, 6, 1),
            "quarterly": date(2026, 4, 1),
            "half": date(2026, 1, 1),
            "annual": date(2025, 7, 1),
        }.items():
            self.assertEqual(list(missing(kind, None, due(july))), [(start, july)])
            self.assertEqual(upcoming(kind, due(start)), july)
        self.assertEqual(latest("monthly", due(date(2026, 11, 1))), date(2026, 11, 1))
        self.assertEqual(upcoming("half", due(july)), date(2027, 1, 1))
        self.assertEqual(
            list(missing("monthly", None, due(date(2024, 3, 1)))),
            [(date(2024, 2, 1), date(2024, 3, 1))],
        )

    def test_empty_database_and_filters(self):
        from edition.insights import READERS, Period
        from staff.management.commands.report_worker import run_once
        from staff.models import ActivityReport

        self.assertEqual(run_once(), 0)
        self.assertFalse(ActivityReport.objects.exists())
        self.assertCountEqual(READERS, (Role.MANAGER, Role.ANALYST, Role.SUPERVISOR))
        for start, end in [
            ("2024-04-04", "2024-01-01"),
            ("2022-01-01", "2024-05-01"),
            ("2024-01-01", "2999-01-01"),
        ]:
            self.assertFalse(
                Period({"start": start, "end": end, "metric": ["received"]}).is_valid()
            )

    def test_metric_filter_and_calendar(self):
        from edition.insights import Period, series
        from staff.reporting import DAY, LABELS, calculate

        today = timezone.localdate()

        def period(keys):
            return Period({"start": today, "end": today, "metric": keys})

        for keys in (["received"], ["issued", "hours"], list(LABELS)):
            form = period(keys)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.cleaned_data["metric"], keys)
            for date_field in ("start", "end"):
                self.assertEqual(
                    form.fields[date_field].widget.attrs["max"], today.isoformat()
                )
            totals, grouped = calculate(0, today, today + DAY, keys)
            self.assertEqual(list(totals), keys)
            self.assertEqual(list(grouped), keys)
            self.assertEqual(
                series(today, today + DAY, grouped)[0][1:], tuple(totals.values())
            )
        self.assertFalse(period([]).is_valid())
        self.assertFalse(period(["unknown"]).is_valid())
        repeated = period(["issued", "issued"])
        self.assertTrue(repeated.is_valid())
        self.assertEqual(repeated.cleaned_data["metric"], ["issued"])
        start = (today - 90 * DAY).replace(day=1)
        totals, grouped = calculate(0, start, today + DAY, list(LABELS))
        self.assertEqual(totals, calculate(0, start, today + DAY)[0])
        self.assertIsNone(totals["hours"])
        self.assertEqual(
            len(series(start, today + DAY, grouped)),
            (today.year - start.year) * 12 + today.month - start.month + 1,
        )
        self.assertFalse(Event.objects.exists())

    def test_event_calendar_limits(self):
        from intake.forms import SampleForm
        from science.views import Submission

        for field in (
            SampleForm.base_fields["collected"],
            Submission.base_fields["started"],
            Submission.base_fields["finished"],
        ):
            self.assertIn(
                f'max="{timezone.localdate()}T23:59"',
                field.widget.render("event", None),
            )


class LabWorkChecks(TestCase):
    def test_sampling_leads_directly_to_receipt(self):
        from django.db import connection

        from edition.form_library import TITLES
        from edition.views import STAGES
        from edition.work_forms import STEPS
        from intake.forms import SamplingForm
        from intake.models import Sample, Sampling

        self.assertEqual(list(STEPS)[:3], ["sampling", "receipt", "decision"])
        self.assertEqual(
            [stage[0] for stage in STAGES[:3]], ["Sampling", "Receipt", "Acceptance"]
        )
        self.assertTrue(issubclass(STEPS["sampling"][2], SamplingForm))
        self.assertNotIn("request", STEPS)
        form = STEPS["sampling"][2]({})
        self.assertFalse(form.is_valid())
        self.assertTrue(
            {
                "identifier",
                "collected",
                "collection_site",
                "sampler",
                "quantity",
                "seal",
            }
            <= form.errors.keys()
        )
        self.assertIn("service", form.errors)
        self.assertNotIn("reference", form.fields)
        self.assertNotIn("work-request", TITLES)
        self.assertTrue(Sample._meta.get_field("sampling").one_to_one)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT tgname FROM pg_trigger WHERE tgrelid='intake_sampling'::regclass AND NOT tgisinternal"
            )
            self.assertIn(("immutable",), cursor.fetchall())
        self.assertFalse(Sampling.objects.exists())

    def test_single_staff_sampling_form(self):
        from intake.forms import SampleForm, TrackingForm
        from staff.models import Policy

        html = get_template("edit.html").render(
            {
                "title": "Sampling",
                "form": SampleForm(policy=Policy()),
                "tracking": TrackingForm(),
                "button": "Save sampling for reception",
            }
        )
        self.assertEqual(html.count('name="identifier"'), 1)
        self.assertEqual(html.count('name="service"'), 1)
        self.assertIn('name="reference"', html)
        self.assertIn("Save draft to add more samples", html)
        self.assertNotIn("Test request", html)
        self.assertNotIn("request_sample", {route.name for route in intake_routes})

    def test_staff_work_queues_and_forms(self):
        from edition.work import ROLES
        from intake.forms import SampleForm
        from science.views import CheckForm, PublishForm, ReviewForm, Submission

        self.assertEqual(
            set(ROLES),
            {
                Role.OFFICER,
                Role.RECEPTION,
                Role.SUPERVISOR,
                Role.QUALITY,
                Role.ANALYST,
                Role.REVIEW,
                Role.SIGN,
            },
        )
        self.assertEqual(reverse("lab_work"), "/work/")
        self.assertTrue(
            {"identifier", "service", "commodity", "collected", "collection_site"}
            <= SampleForm.base_fields.keys()
        )
        for form, required in (
            (
                Submission({}, work=None),
                {
                    "started",
                    "finished",
                    "observation",
                    "raw",
                    "value",
                    "unit",
                    "qualifier",
                    "calculation_version",
                    "identifiers_checked",
                    "conditions",
                    "uncertainty",
                    "conformity",
                },
            ),
            (ReviewForm({}), {"approved", "reason", "evidence_checked"}),
            (CheckForm({}), {"passed", "reason"}),
            (PublishForm({}), {"confirm", "reason"}),
        ):
            self.assertFalse(form.is_valid())
            self.assertEqual(set(form.errors), required)
        self.assertFalse(Event.objects.exists())

    def test_explicit_decisions(self):
        from science.views import CheckForm, ReviewForm

        for field, positive, negative in (
            (CheckForm.base_fields["passed"], "pass", "fail"),
            (ReviewForm.base_fields["approved"], "approve", "return"),
        ):
            self.assertIs(field.clean(positive), True)
            self.assertIs(field.clean(negative), False)


class RegisterControls(TestCase):
    def test_supplied_form_index(self):
        from edition.register_sources import REFERENCE_TYPES, SOURCES
        from edition.registers import READERS, links

        self.assertEqual(len(SOURCES), 21)
        self.assertEqual(len(dict(REFERENCE_TYPES)), len(REFERENCE_TYPES))
        self.assertIn("SOP-028-equipment", dict(REFERENCE_TYPES))
        self.assertIn("SOP-028-calibration", dict(REFERENCE_TYPES))
        self.assertCountEqual(READERS, (Role.QUALITY, Role.SUPERVISOR, Role.ANALYST))
        for role in READERS:
            keys = {item[0] for item in links(role)}
            self.assertTrue(
                {
                    "equipment",
                    "calibration",
                    "stock",
                    "movements",
                    "documents",
                    "register_guide",
                }
                <= keys
            )
            self.assertEqual("references" in keys, role == Role.QUALITY)
            self.assertEqual("samples" in keys, role == Role.ANALYST)
            self.assertEqual("received" in keys, role == Role.SUPERVISOR)

    def test_register_tables_empty_and_protected(self):
        from django.db import connection

        from edition.registers import FORMS
        from science.registers import (
            Equipment,
            EquipmentEntry,
            Movement,
            RegisterDraft,
            RegisterReference,
            StockLot,
        )

        with connection.cursor() as cursor:
            for model in (
                Equipment,
                EquipmentEntry,
                StockLot,
                Movement,
                RegisterDraft,
                RegisterReference,
            ):
                self.assertFalse(model.objects.exists())
                cursor.execute(
                    "SELECT tgname FROM pg_trigger WHERE tgrelid=%s::regclass AND NOT tgisinternal",
                    [model._meta.db_table],
                )
                self.assertIn(("immutable",), cursor.fetchall())
        for cls, _, _ in FORMS.values():
            self.assertFalse(
                {"site", "status", "recorded_by", "change", "resource"}
                & set(cls.base_fields)
            )

    def test_working_copies_are_blank_editable_and_detached(self):
        from django import forms

        from edition.form_library import TITLES, WorkingCopy

        self.assertEqual(len(TITLES), 33)
        with self.assertNumQueries(0):
            for key in TITLES:
                with self.subTest(key=key):
                    form = WorkingCopy(key, {})
                    self.assertFalse(form.is_valid())
                    self.assertTrue(form.non_field_errors())
                    for field in form.fields.values():
                        self.assertFalse(field.disabled)
                        self.assertNotIsInstance(field, forms.ModelChoiceField)
        self.assertFalse(Event.objects.exists())

    def test_offline_tabs(self):
        from io import BytesIO

        from openpyxl import load_workbook

        from edition.form_library import WorkingCopy
        from edition.offline import workbook

        for key in (
            "equipment",
            "calibration",
            "samples",
            "documents",
            "work-sampling",
            "work-receipt",
            "work-disposal",
            "work-analysis",
            "references",
        ):
            wb = load_workbook(BytesIO(workbook(key, "Malaba Laboratory")))
            self.assertEqual(
                [w.title for w in wb if w.sheet_state == "visible"],
                ["Form", "Register"],
            )
            columns = list(WorkingCopy(key).fields.values())
            self.assertEqual(wb["Register"].max_column, len(columns))
            for index, field in enumerate(columns, 1):
                self.assertEqual(wb["Form"].cell(4 + index, 1).value, field.label)
                self.assertEqual(wb["Register"].cell(4, index).value, field.label)
                self.assertIsNone(wb["Register"].cell(5, index).value)
                self.assertIsNone(wb["Form"].cell(4 + index, 2).value)
            self.assertFalse(wb["Form"].protection.sheet)
            self.assertFalse(wb["Register"].protection.sheet)
            wb.close()

    def test_register_deadlines(self):
        from science.registers import deadline

        today = timezone.localdate()
        self.assertEqual(deadline(None), "Unknown")
        self.assertEqual(deadline(today - timedelta(days=1)), "Overdue")
        self.assertEqual(deadline(today), "Due today")
        self.assertEqual(deadline(today + timedelta(days=30)), "Due within 30 days")
        self.assertEqual(deadline(today + timedelta(days=31)), "Scheduled")


class RetentionControls(TestCase):
    def test_seven_stages(self):
        from edition.views import STAGES
        from edition.work_forms import PHASES, STEPS

        self.assertEqual([label for label, _ in STAGES], [label for label, _ in PHASES])
        self.assertEqual(len(PHASES), 7)
        self.assertEqual(PHASES[-1], ("Sample disposal", ("disposal",)))
        self.assertEqual([key for _, keys in PHASES for key in keys], list(STEPS))
        self.assertEqual(reverse("disposal"), "/registers/disposal/")
        self.assertEqual(self.client.get(reverse("disposal")).status_code, 302)

    def test_retention_boundaries(self):
        from django import forms

        from edition.disposal import PreviewForm, RuleForm, applicable, schedule
        from edition.work_forms import DisposalForm
        from science.models import RetentionRule

        now = timezone.now()
        self.assertIsNone(applicable([], now))
        self.assertEqual(schedule(now, None, False, now), (None, "Period required"))
        self.assertEqual(schedule(None, None, False, now), (None, "Check release time"))
        days = RuleForm.base_fields["days"]
        for value in (-1, 0, None):
            with self.assertRaises(forms.ValidationError):
                days.clean(value)
        # Exercise the minimum interval mathematically, without creating sample data.
        interval = timedelta(days=days.min_value)
        rule = RetentionRule(days=days.min_value, created=now - interval)
        self.assertEqual(
            schedule(now - interval, rule, False, now), (now, "Due for review")
        )
        self.assertEqual(schedule(now - interval, rule, True, now), (now, "On hold"))
        self.assertEqual(schedule(now, rule, False, now), (now + interval, "Retained"))
        self.assertEqual(applicable([rule], now), rule)
        self.assertFalse(DisposalForm({}).is_valid())
        self.assertIn("disposed", DisposalForm({"disposed": now + interval}).errors)
        self.assertIn("released", PreviewForm({"released": now + interval}).errors)

    def test_protected_disposal_register(self):
        from django.db import connection

        from science.models import RetentionRule, SampleDisposal

        with connection.cursor() as cursor:
            for model in (RetentionRule, SampleDisposal):
                self.assertFalse(model.objects.exists())
                cursor.execute(
                    "SELECT tgname FROM pg_trigger WHERE tgrelid=%s::regclass AND NOT tgisinternal",
                    [model._meta.db_table],
                )
                self.assertIn(("immutable",), cursor.fetchall())
        self.assertTrue(SampleDisposal._meta.get_field("receipt").one_to_one)


class NotificationControls(TestCase):
    def test_empty_database_for_every_role(self):
        from types import SimpleNamespace

        from staff.models import Assignment, NotificationRead, Site
        from staff.notifications import collect

        for role in Role:
            with self.subTest(role=role):
                # Unsaved references only, so the database stays empty.
                a = Assignment(
                    pk=-1,
                    site=Site(pk=-1),
                    user=User(pk=-1),
                    role=role,
                    ends=timezone.now() + timedelta(days=2),
                )
                items = collect(SimpleNamespace(assignment=a))
                self.assertTrue(
                    any(n.url == reverse("account") for n in items.values())
                )
                if role != Role.ICT:
                    self.assertEqual(len(items), 1)
                else:
                    self.assertTrue(
                        all(
                            n.url in (reverse("controls"), reverse("account"))
                            for n in items.values()
                        )
                    )
        self.assertFalse(NotificationRead.objects.exists())
        self.assertFalse(User.objects.exists())

    def test_deadline_changes_and_assignment_are_distinct(self):
        from staff.models import Assignment
        from staff.notifications import Feed

        feed = Feed(Assignment(pk=-1))
        deadline = feed.today + timedelta(days=2)
        for i in range(4):
            feed.add("due", "Reminder", "", "/", due=deadline)
            feed.today += timedelta(days=1)
        self.assertEqual(
            [n.category for n in feed.items.values()],
            ["Upcoming", "Due tomorrow", "Due today", "Overdue"],
        )
        other = Feed(Assignment(pk=-2))
        other.add("due", "Reminder", "", "/", due=deadline)
        self.assertTrue(other.items.keys().isdisjoint(feed.items))

    @override_settings(DEMO_ONLY=True)
    def test_demo_reads_are_isolated(self):
        from types import SimpleNamespace

        from staff.models import Assignment, NotificationRead, Site
        from staff.notifications import collect, mark

        a = Assignment(
            pk=-1,
            site=Site(pk=-1),
            role=Role.MANAGER,
            ends=timezone.now() + timedelta(days=1),
        )
        first = SimpleNamespace(assignment=a, session={})
        second = SimpleNamespace(assignment=a, session={})
        items = collect(first)
        self.assertTrue(items)
        mark(first, items, list(items))
        self.assertFalse(any(n.unread for n in collect(first).values()))
        self.assertTrue(all(n.unread for n in collect(second).values()))
        self.assertFalse(NotificationRead.objects.exists())


class LaboratoryStandard(TestCase):
    def test_form_mapping_and_clause_coverage(self):
        from edition.form_library import TITLES
        from edition.standards import CONTROLS, FORM_MAP

        self.assertEqual(set(TITLES), set(FORM_MAP))
        self.assertEqual(len(CONTROLS), 29)
        for key, refs in FORM_MAP.items():
            with self.subTest(form=key):
                self.assertTrue(set(refs.split()) <= set(CONTROLS))

    def test_access_and_append_only_register(self):
        from django.db import connection

        from edition.implementation import STAFF, may_edit
        from science.models import ClauseReview

        self.assertNotIn(Role.CLIENT, STAFF)
        for role in Role:
            self.assertEqual(
                may_edit(role, "7.6"), role in (Role.QUALITY, Role.SUPERVISOR)
            )
            self.assertEqual(
                may_edit(role, "7.11"),
                role in (Role.QUALITY, Role.SUPERVISOR, Role.ICT),
            )
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT tgname FROM pg_trigger WHERE tgrelid='science_clausereview'::regclass AND NOT tgisinternal"
            )
            self.assertIn(("immutable",), cursor.fetchall())
        self.assertFalse(ClauseReview.objects.exists())

    def test_assessment_requires_support_and_deadlines(self):
        from edition.implementation import Assessment

        self.assertIn("days", Assessment({"status": "gap"}).errors)
        for choice in ("recorded", "excluded"):
            form = Assessment({"status": choice, "days": 1})
            self.assertTrue(
                {"days", "evidence", "procedure", "reason", "owner"}
                <= form.errors.keys()
            )

    def test_conformity_fields_and_no_default_decision(self):
        from edition.work_forms import Analysis
        from science.quality import RULE_FIELDS, TechnicalEvidence
        from science.views import Submission

        for cls in (TechnicalEvidence, Analysis, Submission):
            kw = {"work": None} if cls is Submission else {}
            self.assertTrue(
                {"conditions", "uncertainty", "conformity"}
                <= cls({}, **kw).errors.keys()
            )
            self.assertTrue(
                set(RULE_FIELDS) <= cls({"conformity": "statement"}, **kw).errors.keys()
            )
            self.assertTrue(
                set(RULE_FIELDS).isdisjoint(cls({"conformity": "result"}, **kw).errors)
            )
            self.assertIn(
                "statement",
                cls(
                    {
                        "conformity": "result",
                        "statement": " " + cls.base_fields["statement"].label,
                    },
                    **kw,
                ).errors,
            )

    def test_offline_clause_mapping(self):
        from io import BytesIO

        from openpyxl import load_workbook

        from edition.offline import workbook

        wb = load_workbook(BytesIO(workbook("work-analysis", "Malaba Laboratory")))
        for sheet in ("Form", "Register"):
            caption = wb[sheet]["A2"].value
            self.assertIn("Measurement uncertainty", caption)
            self.assertNotIn("17025", caption)
            self.assertNotIn("7.6", caption)

    @override_settings(DEMO_ONLY=True)
    def test_quality_action_alert_and_review_history(self):
        from types import SimpleNamespace

        from edition.implementation import Assessment, entries, save_review
        from staff.models import Assignment, Site
        from staff.notifications import collect

        assignment = Assignment(
            pk=-1,
            site=Site(pk=-1),
            role=Role.SUPERVISOR,
            ends=timezone.now() + timedelta(days=1),
        )
        request = SimpleNamespace(assignment=assignment, session={})
        common = {"procedure": "Controlled procedure", "owner": "Owner reference"}
        action = Assessment(
            {**common, "status": "gap", "days": 0, "reason": "Review evidence"}
        )
        self.assertTrue(action.is_valid(), action.errors)
        self.assertTrue(save_review(request, action, "7.6", 1))

        def reminders():
            return [
                item
                for item in collect(request).values()
                if item.title == "Quality action required"
            ]

        (reminder,) = reminders()
        self.assertEqual(reminder.category, "Due today")
        self.assertEqual(reminder.description, "Measurement uncertainty")
        self.assertEqual(reminder.url, reverse("iso_register") + "?topic=7.6")
        update = Assessment(
            {
                **common,
                "status": "recorded",
                "reason": "Reviewed",
                "evidence": "Evidence reference",
            }
        )
        self.assertTrue(update.is_valid(), update.errors)
        self.assertTrue(save_review(request, update, "7.6", 2))
        self.assertFalse(reminders())
        self.assertEqual(
            [(r.version, r.status) for r in entries(request, "7.6")],
            [(2, "recorded"), (1, "gap")],
        )
