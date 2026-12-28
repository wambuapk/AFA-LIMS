from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase
from django.utils import timezone

from .quality import complete
from .reporting import scopes


@timezone.override("Africa/Nairobi")
class TechnicalReviewTests(SimpleTestCase):
    def setUp(self):
        start = datetime(2025, 4, 1, 23, 30, tzinfo=ZoneInfo("Africa/Nairobi"))
        self.entry = SimpleNamespace(
            date=start.date(),
            next_due=start.date() + timedelta(days=1),
            reference="Calibration record",
            outcome="pass",
            malfunction=False,
        )
        run = SimpleNamespace(created=start, calibration_at_assignment=self.entry)
        self.work = SimpleNamespace(run=run, receipt=SimpleNamespace(sample=None))
        self.result = self.work.result = SimpleNamespace(
            work=self.work,
            started=start,
            finished=start + timedelta(minutes=29),
            submitted=start + timedelta(hours=1),
            conditions="Environment record",
            uncertainty="Approved uncertainty wording",
            conformity="result",
            specification="",
            decision_rule="",
            statement="",
        )

    def assert_blocked(self):
        self.assertFalse(complete(self.result))
        self.assertFalse(scopes(self.work).exists())

    def test_calibration_expires_at_local_midnight_even_if_submitted_later(self):
        self.assertTrue(complete(self.result))
        self.result.finished += timedelta(minutes=1)
        self.assert_blocked()

    def test_calibration_requires_satisfactory_traceable_record(self):
        for key, invalid in (
            ("reference", "  "),
            ("malfunction", True),
            ("outcome", "fail"),
            ("next_due", None),
        ):
            with self.subTest(field=key):
                original = getattr(self.entry, key)
                setattr(self.entry, key, invalid)
                self.assert_blocked()
                setattr(self.entry, key, original)
        self.work.run.calibration_at_assignment = None
        self.assert_blocked()

    def test_chronology_and_evidence_required_for_review_and_issue(self):
        start = self.result.started
        for field, invalid in (
            ("started", None),
            ("finished", None),
            ("started", start - timedelta(minutes=1)),
            ("finished", start - timedelta(minutes=1)),
            ("submitted", start),
            ("submitted", timezone.now() + timedelta(days=1)),
            ("uncertainty", " "),
            ("conditions", ""),
            ("conformity", "statement"),
        ):
            with self.subTest(field=field, value=invalid):
                original = getattr(self.result, field)
                setattr(self.result, field, invalid)
                self.assert_blocked()
                setattr(self.result, field, original)
