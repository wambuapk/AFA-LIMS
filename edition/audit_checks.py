"""Isolated, rolled-back audit fixtures. No staff or demo database access."""

from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.db import DatabaseError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice

from intake.models import Case, Receipt, Sample
from science import integrity
from science.models import Certificate, Grant, Resource, Result, Run, Work
from staff.access import BlockedOperation
from staff.models import Assignment, Event, Policy, Role, Site, record


class AuditTrailTests(TestCase):
    def assignment(self, role, site=None):
        user = User.objects.create(username=f"{role}-{User.objects.count()}@afa.go.ke")
        return Assignment.objects.create(
            user=user,
            site=site or self.site,
            role=role,
            authority="Test",
            starts=self.start,
            ends=self.end,
        )

    def sign_in(self, a):
        self.client.force_login(a.user)
        session = self.client.session
        device = TOTPDevice.objects.create(user=a.user, confirmed=True)
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session["assignment"] = a.pk
        session.save()

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=folder.name))
        now = timezone.now()
        self.start, self.end = now - timedelta(days=1), now + timedelta(days=1)
        self.site = Site.objects.create(name="Test", approval="Test", active=True)
        self.author = self.assignment(Role.ANALYST)
        self.qa = self.assignment(Role.QUALITY)
        policy = Policy.objects.create(
            site=self.site, effective=self.start, version="1"
        )
        case = Case.objects.create(
            owner=self.qa, policy=policy, due=self.end.date(), submitted=now
        )
        sample = Sample.objects.create(
            case=case,
            identifier="TEST-SAMPLE",
            commodity="Test",
            service="Test",
            quantity=1,
        )
        self.receipt = Receipt.objects.create(
            sample=sample, receiver=self.qa, quantity=1
        )
        resources = {
            kind: Resource.objects.create(
                site=self.site,
                kind=kind,
                code=kind,
                valid_from=self.start,
                until=self.end,
            )
            for kind in ("instrument", "method", "lot")
        }
        self.run = Run.objects.create(site=self.site, analyst=self.author, **resources)
        Grant.objects.create(
            assignment=self.author,
            method=self.run.method,
            instrument=self.run.instrument,
            starts=self.start,
            until=self.end,
            matrix=sample.commodity,
            service=sample.service,
            evidence="Test",
            suspended=False,
        )
        self.item = self.submit("original")
        self.check_url = reverse("verify_result", args=[self.item.pk])
        self.history = reverse("result_history", args=[self.receipt.lab_id])
        self.trail = reverse("audit_trail")

    def submit(self, value, previous=None):
        work = Work.objects.create(
            run=self.run,
            receipt=self.receipt,
            previous=previous,
            reason="Repeat reason" if previous else "Initial",
        )
        item = Result.objects.create(
            author=self.author,
            work=work,
            value=value,
            raw=ContentFile(b"original evidence", name="test.bin"),
            digest=sha256(b"original evidence").hexdigest(),
        )
        record(
            self.author,
            item,
            integrity.SUBMITTED,
            sha256=item.digest,
            result_v1=integrity.fingerprint(item),
        )
        return item

    def test_submitted_write_is_blocked_and_incident_survives_rollback(self):
        self.sign_in(self.author)
        response = self.client.post(
            reverse("worksheet", args=[self.item.work_id]),
            {"context": self.author.pk, "value": "discarded payload"},
        )
        self.assertContains(response, "Action blocked", status_code=409)
        self.item.refresh_from_db()
        self.assertEqual(self.item.value, "original")
        event = Event.objects.get(action=integrity.BLOCKED)
        self.assertEqual(event.actor, self.author.user)
        self.assertEqual(event.evidence["fields"], ["value"])
        self.assertNotIn("discarded payload", str(event.evidence))
        self.sign_in(self.qa)
        self.assertContains(self.client.get(self.trail + "?tab=alerts"), self.history)
        record(self.qa, self.item, integrity.FAILED, "Other incident")
        single = self.client.get(self.trail, {"tab": "alerts", "q": f"#{event.pk}"})
        self.assertContains(single, integrity.BLOCKED)
        self.assertNotContains(single, "Other incident")
        self.assertContains(
            self.client.get(reverse("notifications")), integrity.BLOCKED
        )
        for model, obj in ((Result, self.item), (Event, event)):
            with self.assertRaises(DatabaseError), transaction.atomic():
                values = (
                    {"value": "changed"} if model is Result else {"action": "changed"}
                )
                model.objects.filter(pk=obj.pk).update(**values)
            with self.assertRaises(DatabaseError), transaction.atomic():
                model.objects.filter(pk=obj.pk).delete()

    def test_evidence_check_and_missing_or_altered_file(self):
        self.sign_in(self.qa)
        self.assertRedirects(
            self.client.post(self.check_url, {"context": self.qa.pk}), self.history
        )
        self.assertTrue(Event.objects.filter(action="Integrity checked").exists())
        path = Path(self.item.raw.path)
        path.write_bytes(b"changed evidence")
        for _ in range(2):
            self.assertEqual(
                self.client.post(self.check_url, {"context": self.qa.pk}).status_code,
                409,
            )
            path.unlink(missing_ok=True)
        self.assertEqual(Event.objects.filter(action=integrity.FAILED).count(), 2)

    def test_altered_record_and_pdf_are_detected(self):
        self.item.value = "modified"
        with self.assertRaises(BlockedOperation):
            integrity.verify_record(self.item)
        self.item.refresh_from_db()
        cert = Certificate.objects.create(
            result=self.item,
            signer=self.qa,
            pdf=b"test",
            digest=sha256(b"test").hexdigest(),
        )
        record(self.qa, cert, integrity.ISSUED, sha256=cert.digest)
        integrity.verify_certificate(cert)
        cert.pdf = b"changed"
        with self.assertRaises(BlockedOperation):
            integrity.verify_certificate(cert)

    def test_comparison_and_role_and_site_boundaries(self):
        self.submit("revised", self.item.work)
        self.sign_in(self.qa)
        response = self.client.get(self.history)
        for text in ("Before", "After", "original", "revised", "Repeat reason"):
            self.assertContains(response, text)
        self.assertContains(
            self.client.get(self.trail + "?tab=results&q=TEST-SAMPLE"), self.history
        )
        record(
            self.author, self.item, integrity.BLOCKED, "Write to a submitted worksheet"
        )
        for role in (Role.MANAGER, Role.ICT, Role.ANALYST):
            a = self.assignment(role)
            self.sign_in(a)
            self.assertEqual(self.client.get(self.history).status_code, 403)
            self.assertEqual(
                self.client.post(self.check_url, {"context": a.pk}).status_code, 403
            )
            response = self.client.get(self.trail + "?tab=alerts")
            self.assertNotContains(response, "TEST-SAMPLE")
            self.assertNotContains(response, "science.Result")
            if role == Role.ANALYST:
                self.assertNotContains(response, integrity.BLOCKED)
            else:
                self.assertContains(response, integrity.BLOCKED)
        other = Site.objects.create(name="Other", approval="Test", active=True)
        self.sign_in(self.assignment(Role.SUPERVISOR, other))
        self.assertEqual(self.client.get(self.history).status_code, 404)
        self.assertNotContains(
            self.client.get(self.trail + "?tab=alerts"), integrity.BLOCKED
        )
        for role in (Role.CLIENT, Role.AUDIT):
            self.sign_in(self.assignment(role))
            self.assertEqual(self.client.get(self.trail).status_code, 403)

    def test_unauthorised_post_keeps_denial_and_records_account(self):
        manager = self.assignment(Role.MANAGER)
        self.sign_in(manager)
        response = self.client.post(
            reverse("worksheet", args=[self.item.work_id]),
            {"context": manager.pk, "value": "discarded payload"},
        )
        self.assertEqual(response.status_code, 403)
        event = Event.objects.get(action="Worksheet submission denied")
        self.assertEqual(event.actor_id, manager.user_id)
        self.assertEqual(event.target, f"staff.Assignment:{manager.pk}")

    @override_settings(DEMO_ONLY=True)
    def test_practice_comparisons_are_session_only(self):
        self.sign_in(self.author)
        session = self.client.session
        session[f"practice_{self.author.pk}"] = {
            "sample": {
                "lab_id": "DEMO-CHECK",
                "log": [
                    {
                        "at": "01 May 2025, 12:00 EAT",
                        "title": "Record result",
                        "role": "Analyst",
                        "fields": [["Result", value]],
                    }
                    for value in ["First", "Second"]
                ],
            }
        }
        session.save()
        response = self.client.get(self.trail + "?tab=results")
        self.assertContains(response, "Before")
        self.assertContains(response, "Second")
        self.assertNotContains(response, "TEST-SAMPLE")
        self.sign_in(self.qa)
        self.assertNotContains(
            self.client.get(self.trail + "?tab=results"), "DEMO-CHECK"
        )
