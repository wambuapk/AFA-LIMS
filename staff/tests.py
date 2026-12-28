from django.apps import apps
from django.conf import settings
from django.db import connection, transaction
from django.template.loader import get_template, render_to_string
from django.test import Client, TestCase
from django.urls import path, reverse

from catalogue.views import COLUMNS, validate
from intake.models import Receipt
from intake.views import SERVICES
from staff.models import Assignment, Event, Role
from staff.views import failure


class EmptyDatabase(TestCase):
    def test_no_operational_data(self):
        for label in ("staff", "intake", "science", "catalogue", "otp_totp", "auth"):
            for model in apps.get_app_config(label).get_models():
                if model._meta.label != "auth.Permission":
                    self.assertFalse(model.objects.exists(), model._meta.label)

    def test_signin_and_no_store(self):
        response = self.client.get("/")
        self.assertContains(response, "Malaba Laboratory")
        self.assertContains(response, "Authenticator code")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(self.client.post("/", {}), "Check your entries")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/").status_code, 403)
        self.assertEqual(self.client.get("/sign-out/").status_code, 405)

    def test_anonymous_denied(self):
        from config.urls import urlpatterns
        from intake.urls import urlpatterns as local

        for url in [*urlpatterns, *local]:
            name = getattr(url, "name", None)
            if not name or name in (
                "login",
                "logout",
                "help",
                "legal",
                "robots",
                "ready",
            ):
                continue
            # Resolve the route pattern without generating a case or record.
            path = (
                "/"
                + ("intake/" if url in local else "")
                + str(url.pattern)
                .replace("<int:pk>", "0")
                .replace("<uuid:pk>", "00000000-0000-0000-0000-000000000000")
            )
            response = (
                self.client.post(path)
                if name in ("label", "submit", "publish", "reply")
                else self.client.get(path)
            )
            self.assertRedirects(
                response, "/", fetch_redirect_response=False, msg_prefix=name
            )
        self.assertFalse(Event.objects.exists())

    def test_template_and_navigation_contract(self):
        for template in (settings.BASE_DIR / "templates").glob("*.html"):
            get_template(template.name)
        for services in SERVICES.values():
            for name, *_ in services:
                self.assertTrue(reverse(name))
        self.assertNotIn(Role.ICT, SERVICES)
        self.assertEqual([url for url, *_ in SERVICES[Role.AUDIT]], ["audit"])
        self.assertFalse(Assignment.objects.exists())

    def test_empty_received(self):
        from django.core.paginator import Paginator

        page = Paginator(Receipt.objects.order_by("pk"), 25).get_page(1)
        html = render_to_string("register.html", {"page": page, "tab": "received"})
        self.assertIn("No samples received yet", html)
        self.assertNotIn("Receive a sample", html)
        filtered = render_to_string(
            "rows.html", {"rows": page, "tab": "received", "q": " "}
        )
        self.assertIn("No matching samples", filtered)
        self.assertNotIn("No samples received yet", filtered)
        self.assertIn("No issued reports", render_to_string("reports.html"))
        self.assertIn("No imports", render_to_string("imports.html"))

    def test_postgresql_guards(self):
        self.assertEqual(connection.vendor, "postgresql")
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT tgrelid::regclass::text FROM pg_trigger WHERE tgname='immutable' AND tgenabled='O'"
            )
            protected = {r[0] for r in cursor.fetchall()}
            self.assertTrue(
                {
                    "staff_event",
                    "intake_receipt",
                    "intake_custody",
                    "science_result",
                    "science_certificate",
                    "science_review",
                    "catalogue_mapping",
                }
                <= protected
            )
            for table, cols in [
                ("intake_receipt", ["sample_id"]),
                ("intake_receipt", ["lab_id"]),
                ("intake_receipt", ["token"]),
                ("science_review", ["result_id"]),
            ]:
                indexes = connection.introspection.get_constraints(cursor, table)
                self.assertTrue(
                    any(x["unique"] and x["columns"] == cols for x in indexes.values())
                )
            cursor.execute(
                "SELECT conname FROM pg_constraint WHERE conname IN ('finite_assignment','positive_observed','separate_text_codes','effectiveness_before_closure')"
            )
            self.assertEqual(len(cursor.fetchall()), 4)

    def test_query_failure(self):
        from django.test import override_settings

        with override_settings(ROOT_URLCONF=__name__, ANONYMOUS_PAGES={"query"}):
            response = Client(raise_request_exception=False).get("/query/")
        self.assertContains(response, "Unavailable", status_code=503)
        self.assertNotContains(response, "No samples received", status_code=503)

    def test_import_requires_records(self):
        for content in (b"", ",".join(COLUMNS).encode()):
            rows, errors, total = validate(content)
            self.assertTrue(errors)
            self.assertEqual((rows, total), ([], 0))

    def test_extensions_closed(self):
        for url in (
            "/media/",
            "/admin/",
            "/client/",
            "/open-data/",
            "/afiis/",
            "/imis/",
        ):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_undefined_metrics(self):
        self.assertIn("No eligible records", render_to_string("summary.html"))


def failing_query(request):
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT 1/0")


urlpatterns = [path("query/", failing_query, name="query")]
handler500 = failure
