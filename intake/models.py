import uuid
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models as m
from django.utils import timezone

from staff.models import Assignment, Policy


class Case(m.Model):
    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    policy = m.ForeignKey(Policy, on_delete=m.PROTECT)
    owner = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    kind = m.CharField(
        max_length=12, choices=[("border", "Border"), ("other", "Non-border")]
    )
    reference = m.CharField("AFIIS or authorised non-border reference", max_length=80)
    consignment = m.CharField(max_length=100, blank=True)
    priority = m.CharField(
        max_length=10, choices=[("routine", "Routine"), ("urgent", "Urgent")]
    )
    due = m.DateField("Due date")
    submitted = m.DateTimeField(null=True, editable=False)
    revision = m.PositiveIntegerField(default=1)
    created = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["owner", "kind", "reference"], name="unique_submission"
            )
        ]

    def __str__(self):
        return self.reference


class Declaration(m.Model):
    identifier = m.CharField("Sample identifier", max_length=80)
    seal = m.CharField("Seal identifier or observed seal state", max_length=80)
    quantity = m.DecimalField(
        max_digits=15,
        decimal_places=5,
        validators=[MinValueValidator(Decimal("0.00001"))],
    )
    unit = m.CharField(max_length=24)
    condition = m.CharField(max_length=160)

    class Meta:
        abstract = True


class Sampling(Declaration):
    """Original collection record, retained independently of physical receipt."""

    id = m.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    policy = m.ForeignKey(Policy, on_delete=m.PROTECT)
    recorded = m.DateTimeField(auto_now_add=True)
    collected = m.DateTimeField("Collection date and time · EAT")
    collection_site = m.CharField("Collection site reference", max_length=120)
    agreement = m.CharField(
        "Scope and agreement review reference", max_length=140, blank=True
    )
    sampler = m.CharField("Sampling officer reference", max_length=100)
    plan = m.CharField(
        "Sampling plan or custody record reference", max_length=140, blank=True
    )
    lot = m.CharField(max_length=100)
    commodity = m.CharField(max_length=120)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=m.Q(quantity__gt=0), name="positive_collection"
            ),
            m.CheckConstraint(
                condition=m.Q(collected__lte=m.F("recorded")),
                name="collection_before_record",
            ),
            m.UniqueConstraint(
                fields=["owner", "identifier", "collected"], name="distinct_collection"
            ),
        ]


class Sample(Declaration):
    sampling = m.OneToOneField(Sampling, on_delete=m.PROTECT, null=True, editable=False)
    case = m.ForeignKey(Case, on_delete=m.PROTECT, related_name="samples")
    lot = m.CharField(max_length=100)
    commodity = m.CharField(max_length=120)
    service = m.CharField(max_length=160)
    collected = m.DateTimeField("Collection date and time · EAT", null=True, blank=True)
    collection_site = m.CharField(
        "Collection site reference", max_length=120, blank=True
    )

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["case", "identifier"], name="distinct_field_code"
            ),
            m.CheckConstraint(condition=m.Q(quantity__gt=0), name="positive_expected"),
        ]


class Receipt(Declaration):
    sample = m.OneToOneField(Sample, on_delete=m.PROTECT)
    lab_id = m.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    token = m.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    receiver = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    received = m.DateTimeField(default=timezone.now)
    location = m.CharField(max_length=120)
    differences = m.JSONField(default=list)

    class Meta:
        constraints = [
            m.CheckConstraint(condition=m.Q(quantity__gt=0), name="positive_observed")
        ]

    @property
    def status(self):
        if hasattr(self, "disposal"):
            return "Disposed"
        if hasattr(self, "decision"):
            return self.decision.get_outcome_display()
        return (
            "Discrepancy on hold"
            if self.differences
            else "Physically received · awaiting decision"
        )

    @property
    def eligible(self):
        return (
            not hasattr(self, "disposal")
            and hasattr(self, "decision")
            and self.decision.outcome in ("accept", "qualified")
            and not self.holds.filter(released__isnull=True).exists()
        )


class Decision(m.Model):
    receipt = m.OneToOneField(Receipt, on_delete=m.PROTECT)
    outcome = m.CharField(
        max_length=16,
        choices=[
            ("accept", "Accepted"),
            ("qualified", "Qualified acceptance"),
            ("reject", "Rejected"),
        ],
    )
    reason = m.TextField(max_length=1200)
    officer = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)


class Notice(m.Model):
    case = m.ForeignKey(Case, on_delete=m.PROTECT)
    decision = m.OneToOneField(Decision, on_delete=m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)


class Custody(m.Model):
    receipt = m.ForeignKey(Receipt, on_delete=m.PROTECT, related_name="history")
    actor = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    at = m.DateTimeField(default=timezone.now)
    location = m.CharField(max_length=120)
    reason = m.CharField(max_length=200)


class Hold(m.Model):
    receipt = m.ForeignKey(Receipt, on_delete=m.PROTECT, related_name="holds")
    reason = m.TextField()
    opened = m.DateTimeField(auto_now_add=True)
    released = m.DateTimeField(null=True)


class EvidenceGrant(m.Model):
    assignment = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    case = m.ForeignKey(Case, on_delete=m.PROTECT)
    authority = m.CharField(max_length=240)
    expires = m.DateTimeField()
    revoked = m.BooleanField(default=False)


class Entitlement(m.Model):
    assignment = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    case = m.ForeignKey(Case, on_delete=m.PROTECT)
    verification = m.CharField(max_length=200)
    revoked = m.BooleanField(default=False)
    expires = m.DateTimeField()


class Clarification(m.Model):
    entitlement = m.ForeignKey(Entitlement, on_delete=m.PROTECT)
    question = m.TextField()
    asked = m.DateTimeField(auto_now_add=True)
    answer = m.TextField(blank=True)
    answered = m.DateTimeField(null=True)
