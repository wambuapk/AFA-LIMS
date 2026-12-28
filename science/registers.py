"""Site resources own their master data. Log entries are append-only."""

from datetime import timedelta

from django.core.validators import MinValueValidator
from django.db import models as m
from django.utils import timezone

from staff.models import Assignment


class Equipment(m.Model):
    resource = m.OneToOneField(
        "science.Resource", on_delete=m.PROTECT, related_name="equipment"
    )
    name = m.CharField("Name and model", max_length=160)
    serial = m.CharField("Serial number", max_length=100)
    brand = m.CharField(max_length=100)
    location = m.CharField("Workstation or location", max_length=140)
    span = m.CharField("Range and resolution", max_length=140)
    critical_use = m.CharField(max_length=160)
    frequency = m.CharField("Calibration frequency", max_length=100)
    maintenance_due = m.DateField("Initial maintenance due")
    calibration_due = m.DateField("Initial calibration due")

    def __str__(self):
        return f"{self.resource.code} · {self.name} · {self.resource.version}"

    @property
    def schedule(self):
        rows = self.entries.all()
        cal = next((e for e in rows if e.kind == "calibration"), None)
        service = next((e for e in rows if e.kind == "maintenance"), None)
        return (
            cal.date if cal else None,
            cal.next_due if cal else self.calibration_due,
            service.next_due if service else self.maintenance_due,
        )


class EquipmentEntry(m.Model):
    equipment = m.ForeignKey(Equipment, on_delete=m.PROTECT, related_name="entries")
    recorded_by = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    recorded = m.DateTimeField(auto_now_add=True)
    kind = m.CharField(
        "Record type",
        max_length=24,
        choices=[
            ("calibration", "Calibration"),
            ("verification", "Intermediate check"),
            ("maintenance", "Maintenance"),
            ("repair", "Repair"),
            ("fault", "Breakdown"),
            ("excursion", "Environmental excursion"),
        ],
    )
    date = m.DateField("Date performed")
    workstation = m.CharField(max_length=140)
    control_range = m.CharField(max_length=140, blank=True)
    performed = m.CharField("Work performed or finding", max_length=360)
    reference = m.CharField("Certificate or service record reference", max_length=140)
    report_date = m.DateField("Report date")
    performed_by = m.CharField(
        "Performed by · approved provider or staff reference", max_length=140
    )
    malfunction = m.BooleanField("Malfunction reported")
    outcome = m.CharField(
        max_length=12,
        choices=[
            ("pass", "Satisfactory"),
            ("fail", "Unsatisfactory"),
            ("pending", "Awaiting review"),
        ],
    )
    action = m.CharField("Corrective action reference", max_length=140, blank=True)
    next_due = m.DateField("Next due date", null=True, blank=True)
    review = m.CharField("QA review or comments reference", max_length=180, blank=True)

    class Meta:
        ordering = ("-date", "-pk")
        constraints = (
            m.UniqueConstraint(
                fields=["equipment", "kind", "reference"], name="equipment_entry_once"
            ),
            m.CheckConstraint(
                condition=m.Q(report_date__gte=m.F("date")),
                name="equipment_report_dates",
            ),
            m.CheckConstraint(
                condition=m.Q(next_due__gt=m.F("date"))
                | (m.Q(next_due=None) & ~m.Q(kind__in=("calibration", "maintenance"))),
                name="equipment_next_due",
            ),
        )

    @property
    def requires_hold(self):
        return self.malfunction or self.outcome != "pass" or self.kind == "fault"


class StockLot(m.Model):
    resource = m.OneToOneField(
        "science.Resource", on_delete=m.PROTECT, related_name="stock"
    )
    category = m.CharField(
        max_length=24,
        choices=[
            ("reagent", "Reagent"),
            ("standard", "Reference standard"),
            ("consumable", "Consumable"),
            ("other", "Other material"),
        ],
    )
    name = m.CharField("Item name", max_length=160)
    grade = m.CharField("Grade or purity", max_length=100, blank=True)
    supplier = m.CharField(max_length=140)
    location = m.CharField("Store or location", max_length=140)
    storage = m.CharField("Storage requirements reference", max_length=180, blank=True)
    safety = m.CharField("Safety data sheet reference", max_length=160, blank=True)
    unit = m.CharField("Stock unit", max_length=24)
    reorder = m.DecimalField(
        "Low stock threshold",
        max_digits=16,
        decimal_places=4,
        validators=[MinValueValidator(0)],
    )

    def __str__(self):
        return f"{self.name} · {self.resource.code} · {self.resource.version} ({self.unit})"

    @property
    def balance(self):
        return self.movements.aggregate(total=m.Sum("change", default=0))["total"]

    @property
    def low(self):
        return self.balance <= self.reorder


class Movement(m.Model):
    lot = m.ForeignKey(StockLot, on_delete=m.PROTECT, related_name="movements")
    recorded_by = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    recorded = m.DateTimeField(auto_now_add=True)
    kind = m.CharField(
        "Movement",
        max_length=20,
        choices=[
            ("receipt", "Receipt"),
            ("open", "First opening"),
            ("use", "Issue or use"),
            ("increase", "Adjustment in"),
            ("decrease", "Adjustment out"),
            ("disposal", "Disposal"),
        ],
    )
    change = m.DecimalField(max_digits=16, decimal_places=4)
    date = m.DateField("Transaction date")
    reference = m.CharField("Unique transaction reference", max_length=140)
    reason = m.CharField("Reason or supporting record", max_length=240)

    class Meta:
        ordering = ("-date", "-pk")
        constraints = (
            m.UniqueConstraint(
                fields=["lot", "reference"], name="stock_reference_once"
            ),
            m.UniqueConstraint(
                fields=["lot"], condition=m.Q(kind="open"), name="stock_open_once"
            ),
            m.CheckConstraint(
                condition=(
                    m.Q(kind__in=("receipt", "increase"), change__gt=0)
                    | m.Q(kind__in=("use", "decrease", "disposal"), change__lt=0)
                    | m.Q(kind="open", change=0)
                ),
                name="stock_direction",
            ),
        )


def deadline(value):
    if not value:
        return "Unknown"
    today = timezone.localdate()
    if value < today:
        return "Overdue"
    if value == today:
        return "Due today"
    if value <= today + timedelta(days=30):
        return "Due within 30 days"
    return "Scheduled"


class RegisterReference(m.Model):
    """Quality-only index to controlled originals. Store no document contents."""

    site = m.ForeignKey("staff.Site", on_delete=m.PROTECT)
    recorded_by = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    recorded = m.DateTimeField(auto_now_add=True)
    source = m.CharField("Form or register", max_length=40)
    reference = m.CharField("Controlled record ID", max_length=100)
    version = m.CharField("Revision", max_length=80)
    date = m.DateField("Record date")
    location = m.CharField("File or archive reference", max_length=120)
    review_due = m.DateField("Review due", null=True, blank=True)

    class Meta:
        ordering = ("-date", "-pk")
        constraints = (
            m.UniqueConstraint(
                fields=("site", "source", "reference", "version"),
                name="controlled_reference_version",
            ),
            m.CheckConstraint(
                condition=m.Q(review_due__gte=m.F("date")) | m.Q(review_due=None),
                name="reference_review_date",
            ),
        )


class RegisterDraft(m.Model):
    """Private, versioned working copies. Never used to calculate live registers."""

    owner = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    site = m.ForeignKey("staff.Site", on_delete=m.PROTECT)
    template = m.CharField(max_length=48)
    series = m.UUIDField()
    version = m.PositiveIntegerField()
    saved = m.DateTimeField(auto_now_add=True)
    values = m.JSONField()
    reason = m.CharField(max_length=240, blank=True)

    class Meta:
        constraints = (
            m.UniqueConstraint(fields=("series", "version"), name="draft_revision_once"),
        )
        ordering = ("-saved", "-pk")
