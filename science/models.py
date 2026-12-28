from uuid import uuid4

from django.db import models as m
from django.db.models import F, Q
from django.utils import timezone

from intake.models import Receipt
from staff.models import Assignment, Site


class Resource(m.Model):
    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    kind = m.CharField(
        max_length=20,
        choices=[
            ("instrument", "Equipment"),
            ("lot", "Material lot"),
            ("method", "Controlled method"),
            ("document", "Controlled document"),
        ],
    )
    code = m.CharField(max_length=120)
    version = m.CharField(max_length=80)
    evidence = m.CharField(max_length=240)
    valid_from = m.DateTimeField()
    until = m.DateTimeField()
    status = m.CharField(
        max_length=16,
        default="unknown",
        choices=[
            ("unknown", "Unknown"),
            ("current", "Released"),
            ("blocked", "Quarantined"),
            ("recalled", "Recalled"),
            ("retired", "Superseded"),
        ],
    )

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["site", "kind", "code", "version"], name="resource_version"
            ),
            m.CheckConstraint(
                condition=Q(until__gt=F("valid_from")), name="finite_resource"
            ),
        ]


class Grant(m.Model):
    assignment = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    method = m.ForeignKey(Resource, on_delete=m.PROTECT, related_name="+")
    instrument = m.ForeignKey(Resource, on_delete=m.PROTECT, related_name="+")
    matrix = m.CharField(max_length=120)
    service = m.CharField(max_length=160)
    evidence = m.CharField(max_length=240)
    starts = m.DateTimeField()
    until = m.DateTimeField()
    suspended = m.BooleanField(default=True)


class Run(m.Model):
    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    analyst = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    method = m.ForeignKey(Resource, on_delete=m.PROTECT, related_name="method_runs")
    instrument = m.ForeignKey(
        Resource, on_delete=m.PROTECT, related_name="equipment_runs"
    )
    lot = m.ForeignKey(Resource, on_delete=m.PROTECT, related_name="lot_runs")
    held = m.BooleanField(default=False)
    created = m.DateTimeField(auto_now_add=True)

    @property
    def calibration_at_assignment(self):

        return EquipmentEntry.objects.filter(
            equipment__resource_id=self.instrument_id,
            equipment__resource__site_id=self.site_id,
            kind="calibration",
            recorded__lte=self.created,
            date__lte=timezone.localdate(self.created),
        ).first()


class Check(m.Model):
    run = m.ForeignKey(Run, on_delete=m.PROTECT, related_name="checks")
    officer = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)
    passed = m.BooleanField()
    reason = m.TextField(max_length=1200)


class Work(m.Model):
    run = m.ForeignKey(Run, on_delete=m.PROTECT, related_name="work")
    receipt = m.ForeignKey(Receipt, on_delete=m.PROTECT)
    previous = m.OneToOneField(
        "self", null=True, blank=True, on_delete=m.PROTECT, related_name="revision"
    )
    reason = m.TextField()

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["receipt"], condition=Q(previous=None), name="one_original"
            )
        ]


class Result(m.Model):
    work = m.OneToOneField(Work, on_delete=m.PROTECT)
    author = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    started = m.DateTimeField("Work started · EAT", null=True)
    finished = m.DateTimeField("Work completed · EAT", null=True)
    deviation = m.CharField(
        "Deviation or exception reference", max_length=180, blank=True
    )
    conditions = m.CharField(
        "Environment and traceability record reference", max_length=180, blank=True
    )
    uncertainty = m.CharField(
        "Measurement uncertainty or justified exclusion", max_length=240, blank=True
    )
    conformity = m.CharField(
        "Reporting basis",
        max_length=12,
        blank=True,
        choices=[("result", "Result only"), ("statement", "Statement of conformity")],
    )
    specification = m.CharField(
        "Specification, version and limit", max_length=200, blank=True
    )
    decision_rule = m.CharField(
        "Approved decision rule and authority", max_length=200, blank=True
    )
    statement = m.CharField("Authorised conformity wording", max_length=240, blank=True)
    observation = m.TextField(max_length=3000)
    raw = m.FileField(upload_to="raw/%Y/%m/")
    digest = m.CharField(max_length=64)
    unit = m.CharField(max_length=40)
    qualifier = m.CharField(max_length=120)
    calculation_version = m.CharField(max_length=120)
    value = m.CharField(max_length=120)
    submitted = m.DateTimeField(auto_now_add=True)


class Review(m.Model):
    result = m.OneToOneField(Result, on_delete=m.PROTECT)
    reviewer = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    approved = m.BooleanField()
    reason = m.TextField(max_length=1200)
    at = m.DateTimeField(auto_now_add=True)


class Certificate(m.Model):
    id = m.UUIDField(default=uuid4, primary_key=True, editable=False)
    result = m.OneToOneField(Result, on_delete=m.PROTECT)
    signer = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    issued = m.DateTimeField(default=timezone.now)
    reason = m.TextField(max_length=1200)
    pdf = m.BinaryField()
    digest = m.CharField(max_length=64)
    previous = m.OneToOneField(
        "self", on_delete=m.PROTECT, null=True, related_name="replacement"
    )


class Withdrawal(m.Model):
    certificate = m.OneToOneField(Certificate, on_delete=m.PROTECT)
    officer = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    reason = m.TextField()
    at = m.DateTimeField(auto_now_add=True)


class Impact(m.Model):
    certificate = m.ForeignKey(Certificate, on_delete=m.PROTECT, related_name="impacts")
    qc = m.ForeignKey(Check, on_delete=m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["certificate", "qc"], name="unique_impact")
        ]


class Delivery(m.Model):
    certificate = m.ForeignKey(
        Certificate, on_delete=m.PROTECT, related_name="deliveries"
    )
    action = m.CharField(
        max_length=20,
        choices=[
            ("issue", "Issue"),
            ("withdraw", "Withdrawal"),
            ("amend", "Amendment"),
            ("impact", "Impact assessment"),
        ],
    )
    queued = m.DateTimeField(auto_now_add=True)
    delivered = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["certificate", "action"], name="one_outbox_event"
            )
        ]


class CorrectiveAction(m.Model):
    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    finding = m.TextField()
    containment = m.TextField()
    cause = m.TextField()
    action = m.TextField()
    owner = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    due = m.DateField()
    evidence = m.TextField()
    effectiveness = m.TextField(blank=True)
    closed = m.DateTimeField(null=True)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=Q(closed=None) | Q(effectiveness__regex=r"\S"),
                name="effectiveness_before_closure",
            )
        ]


class ReportingScope(m.Model):
    """An approved laboratory decision, independent of the commodity catalogue."""

    policy = m.ForeignKey("staff.Policy", on_delete=m.PROTECT)
    method = m.ForeignKey(Resource, on_delete=m.PROTECT)
    matrix = m.CharField(max_length=120)
    service = m.CharField(max_length=160)
    unit = m.CharField(max_length=40)
    calculation_version = m.CharField(max_length=120)
    approval = m.CharField(max_length=240)
    wording = m.TextField()
    specification = m.CharField(max_length=200, blank=True)
    decision_rule = m.CharField(max_length=200, blank=True)
    starts = m.DateTimeField()
    until = m.DateTimeField()
    suspended = m.BooleanField(default=True)


class AggregateDraft(m.Model):
    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    author = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    month = m.DateField()
    created = m.DateTimeField(auto_now_add=True)
    received = m.PositiveIntegerField()
    definition = m.CharField(max_length=200)
    exclusions = m.CharField(max_length=200)


# Load the register models as part of Django model discovery.
from .registers import Equipment, EquipmentEntry, Movement, StockLot  # noqa: E402,F401


class RetentionRule(m.Model):
    """Append-only approved periods, matched within a laboratory."""

    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    author = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    commodity = m.CharField(max_length=120)
    service = m.CharField(max_length=160)
    days = m.PositiveIntegerField()
    approval = m.CharField(max_length=160)
    created = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            m.CheckConstraint(condition=Q(days__gt=0), name="retention_positive"),
        ]


class SampleDisposal(m.Model):
    """Confirmation of an actual event. Retain the full evidence chain."""

    receipt = m.OneToOneField(Receipt, on_delete=m.PROTECT, related_name="disposal")
    certificate = m.ForeignKey(Certificate, on_delete=m.PROTECT)
    rule = m.ForeignKey(RetentionRule, on_delete=m.PROTECT)
    recorded_by = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    due = m.DateTimeField()
    disposed = m.DateTimeField()
    recorded = m.DateTimeField(auto_now_add=True)
    officer = m.CharField(max_length=100)
    reference = m.CharField(max_length=160)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=Q(disposed__gte=F("due"), disposed__lte=F("recorded")),
                name="disposal_after_retention",
            ),
        ]


class ClauseReview(m.Model):
    """Append-only implementation register. No accreditation decisions."""

    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    clause = m.CharField(max_length=8)
    version = m.PositiveIntegerField()
    author = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    recorded = m.DateTimeField(default=timezone.now)
    procedure = m.CharField(max_length=140)
    owner = m.CharField(max_length=100)
    evidence = m.CharField(max_length=180, blank=True)
    status = m.CharField(
        max_length=12,
        choices=[
            ("gap", "Action required"),
            ("recorded", "Evidence recorded"),
            ("excluded", "Outside scope"),
        ],
    )
    reason = m.CharField(max_length=280)
    due = m.DateField(null=True)

    class Meta:
        constraints = (
            m.UniqueConstraint(
                fields=("site", "clause", "version"), name="site_clause_version"
            ),
            m.CheckConstraint(
                condition=m.Q(status="gap", due__isnull=False)
                | (
                    m.Q(status__in=["recorded", "excluded"], due=None)
                    & ~m.Q(evidence="")
                ),
                name="clause_evidence_or_action",
            ),
        )
