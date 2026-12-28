from django.db import models as m

from staff.models import Assignment


class Batch(m.Model):
    source = m.CharField(max_length=240)
    version = m.CharField(max_length=80)
    digest = m.CharField(max_length=64, unique=True)
    officer = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)
    total = m.PositiveIntegerField()
    errors = m.JSONField()


class Mapping(m.Model):
    batch = m.ForeignKey(Batch, on_delete=m.PROTECT, related_name="rows")
    eac = m.CharField(max_length=8)
    kenya = m.CharField(max_length=10)
    commodity = m.CharField(max_length=160)
    form = m.CharField(max_length=160)
    scheme = m.CharField(max_length=80)
    valid_from = m.DateField()
    valid_until = m.DateField(null=True)
    verification = m.CharField(max_length=160)

    class Meta:
        constraints = [
            m.CheckConstraint(
                condition=m.Q(eac__regex="^[0-9]{8}$", kenya__regex="^[0-9]{10}$"),
                name="separate_text_codes",
            ),
            m.UniqueConstraint(
                fields=[
                    "batch",
                    "eac",
                    "kenya",
                    "commodity",
                    "form",
                    "scheme",
                    "valid_from",
                ],
                name="distinct_mapping",
            ),
        ]


class Publication(m.Model):
    batch = m.OneToOneField(Batch, on_delete=m.PROTECT)
    owner = m.ForeignKey(Assignment, on_delete=m.PROTECT)
    reason = m.CharField(max_length=240)
    at = m.DateTimeField(auto_now_add=True)
