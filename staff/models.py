from django.contrib.auth.models import User
from django.db import models as m
from django.utils import timezone


class Role(m.TextChoices):
    OFFICER = "request", "Requesting officer"
    RECEPTION = "receive", "Reception"
    SUPERVISOR = "supervise", "Supervisor"
    ANALYST = "analyse", "Analyst"
    REVIEW = "review", "Technical reviewer"
    SIGN = "sign", "Signatory"
    QUALITY = "quality", "Quality officer"
    MANAGER = "manage", "Management"
    ICT = "ict", "ICT"
    AUDIT = "audit", "Auditor"
    CLIENT = "client", "Verified client"


class Site(m.Model):
    name = m.CharField(max_length=120, unique=True)
    approval = m.CharField(max_length=160)
    active = m.BooleanField(default=False)


class Policy(m.Model):
    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    version = m.CharField(max_length=40)
    approval = m.CharField(max_length=160)
    effective = m.DateTimeField()
    services = m.JSONField(default=list)
    locations = m.JSONField(default=list)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["site", "version"], name="unique_policy_version"
            ),
            m.UniqueConstraint(
                fields=["site", "effective"], name="unique_effective_date"
            ),
        ]


class Assignment(m.Model):
    user = m.ForeignKey(User, on_delete=m.PROTECT)
    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    role = m.CharField(choices=Role, max_length=20)
    starts = m.DateTimeField()
    ends = m.DateTimeField()
    authority = m.CharField(max_length=160)
    revoked = m.BooleanField(default=False)
    catalogue_owner = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=m.Q(ends__gt=m.F("starts")), name="finite_assignment"
            )
        ]

    @classmethod
    def available(cls, user):
        now = timezone.now()
        return (
            cls.objects.select_related("site")
            .filter(
                user=user,
                user__is_active=True,
                starts__lte=now,
                ends__gt=now,
                revoked=False,
                site__active=True,
                role__in=Role.values,
            )
            .exclude(authority="")
            .exclude(site__approval="")
        )

    def policy(self):
        return (
            Policy.objects.filter(site=self.site, effective__lte=timezone.now())
            .exclude(approval="")
            .order_by("-effective")
            .first()
        )


class Event(m.Model):
    at = m.DateTimeField(auto_now_add=True)
    assignment = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    actor = m.ForeignKey(User, on_delete=m.PROTECT)
    role = m.CharField(max_length=20)
    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    action = m.CharField(max_length=80)
    target = m.CharField(max_length=100)
    reason = m.TextField(blank=True)
    evidence = m.JSONField(default=dict)

    class Meta:
        indexes = [
            m.Index(fields=["target", "action"], name="audit_target_action"),
            m.Index(fields=["site", "-at", "-id"], name="audit_site_time"),
            m.Index(fields=["site", "action", "-at"], name="audit_site_action_time"),
        ]


def record(a, obj, action, reason="", **evidence):
    return Event.objects.create(
        assignment=a,
        actor=a.user,
        site=a.site,
        role=a.role,
        action=action,
        target=f"{obj._meta.label}:{obj.pk}",
        reason=reason,
        evidence=evidence,
    )


class Activation(m.Model):
    """Internal gates. A row alone never enables outbound connectivity."""

    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    capability = m.CharField(
        max_length=20,
        choices=[
            (key, key)
            for key in (
                "client",
                "statistics",
                "AFIIS",
                "IMIS",
                "instrument",
                "consignment",
            )
        ],
    )
    approved = m.CharField(max_length=240)
    validation = m.CharField(max_length=240)
    expires = m.DateTimeField()
    enabled = m.BooleanField(default=False)

    @classmethod
    def permits(cls, site, key):
        return cls.objects.filter(
            site=site,
            capability=key,
            enabled=True,
            expires__gt=timezone.now(),
            approved__regex=r"\S",
            validation__regex=r"\S",
        ).exists()


class LoginWindow(m.Model):
    """Short-lived HMAC buckets shared across application workers."""

    bucket = m.CharField(max_length=64, primary_key=True)
    expires = m.DateTimeField(db_index=True)
    attempts = m.PositiveIntegerField(default=0)


class ActivityReport(m.Model):
    """A frozen internal summary, separate from laboratory certificates."""

    site = m.ForeignKey(Site, on_delete=m.PROTECT)
    kind = m.CharField(max_length=16)
    start = m.DateField()
    end = m.DateField()  # exclusive, Africa/Nairobi
    due = m.DateTimeField()
    generated = m.DateTimeField(auto_now_add=True)
    metrics = m.JSONField()
    version = m.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["site", "kind", "end"], name="one_site_return"),
            m.CheckConstraint(
                condition=m.Q(end__gt=m.F("start")), name="valid_return_dates"
            ),
        ]
        ordering = ["-due", "kind"]


class NotificationRead(m.Model):
    """Read receipts only. Notification text and access are derived at viewing time."""

    assignment = m.ForeignKey(Assignment, on_delete=m.CASCADE)
    key = m.CharField(max_length=64)
    read_at = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = (
            m.UniqueConstraint(
                fields=("assignment", "key"), name="one_read_per_assignment_alert"
            ),
        )
