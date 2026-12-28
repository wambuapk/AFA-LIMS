"""Site-only, internal management information. Boundary dates are local and half-open."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDay, TruncMonth
from django.utils import timezone

from intake.models import Case, Decision, Hold, Receipt
from science.models import (
    Certificate,
    Check,
    CorrectiveAction,
    Result,
    Review,
    SampleDisposal,
    Withdrawal,
)

from .models import ActivityReport, Site

EAT = ZoneInfo("Africa/Nairobi")
DAY = timedelta(days=1)
SCHEDULE = {
    "daily": ("Daily", "Weekdays · Monday includes Friday to Sunday"),
    "weekly": ("Weekly", "Monday · previous Monday to Sunday"),
    "monthly": ("Monthly", "First day of the month"),
    "quarterly": ("Quarterly", "1 January, April, July and October"),
    "half": ("Half-year", "1 January and 1 July"),
    "annual": ("Annual", "1 July · financial year ending 30 June"),
}
LABELS = {
    "requests": "Sampling registrations",
    "received": "Samples received",
    "accepted": "Accepted",
    "qualified": "Qualified acceptances",
    "rejected": "Rejected",
    "holds": "Holds opened",
    "results": "Results submitted",
    "reviews": "Technical reviews",
    "failed_qc": "Failed QC checks",
    "issued": "Certificates issued",
    "amended": "Amended issues",
    "withdrawn": "Withdrawals",
    "disposed": "Samples disposed",
    "closed": "Corrective actions closed",
    "hours": "Mean turnaround (hours)",
}


def midnight(d):
    return datetime.combine(d, time.min, EAT)


def due(d):
    return datetime.combine(d, time(6), EAT)


def boundary(kind, d):
    """Most recent calendar boundary on or before d."""
    if kind == "daily":
        return d - DAY * max(d.weekday() - 4, 0)
    if kind == "weekly":
        return d - DAY * d.weekday()
    if kind == "annual":
        return d.replace(year=d.year - int(d.month < 7), month=7, day=1)
    step = {"monthly": 1, "quarterly": 3, "half": 6}[kind]
    return d.replace(month=((d.month - 1) // step) * step + 1, day=1)


def latest(kind, now):
    day = now.astimezone(EAT).date()
    return boundary(kind, day if now >= due(day) else day - DAY)


def upcoming(kind, now):
    end = latest(kind, now)
    if kind == "daily":
        return end + DAY * (3 if end.weekday() == 4 else 1)
    if kind == "weekly":
        return end + DAY * 7
    year, month = divmod(
        end.month - 1 + {"monthly": 1, "quarterly": 3, "half": 6, "annual": 12}[kind],
        12,
    )
    return end.replace(year=end.year + year, month=month + 1)


def events(site):
    """Each series uses its own event time. Never export free text or identifiers."""
    receipts = Receipt.objects.filter(sample__case__policy__site=site)
    decisions = Decision.objects.filter(receipt__in=receipts)
    certs = Certificate.objects.filter(result__work__run__site=site)
    return {
        "requests": (Case.objects.filter(policy__site=site), "submitted"),
        "received": (receipts, "received"),
        "accepted": (decisions.filter(outcome="accept"), "at"),
        "qualified": (decisions.filter(outcome="qualified"), "at"),
        "rejected": (decisions.filter(outcome="reject"), "at"),
        "holds": (Hold.objects.filter(receipt__in=receipts), "opened"),
        "results": (Result.objects.filter(work__run__site=site), "submitted"),
        "reviews": (Review.objects.filter(result__work__run__site=site), "at"),
        "failed_qc": (Check.objects.filter(run__site=site, passed=False), "at"),
        "issued": (certs, "issued"),
        "amended": (certs.filter(previous__isnull=False), "issued"),
        "withdrawn": (Withdrawal.objects.filter(certificate__in=certs), "at"),
        "disposed": (SampleDisposal.objects.filter(receipt__in=receipts), "disposed"),
        "closed": (CorrectiveAction.objects.filter(site=site), "closed"),
    }


def calculate(site, start, end, selected=None):
    """Scheduled reports keep every total. Custom ranges group only selected events."""
    if end <= start:
        raise ValueError("Empty period")
    grouped = selected is not None
    keys = LABELS if selected is None else selected
    metrics, series = {}, {}
    sources = events(site)
    certificates, issued = sources["issued"]
    sources["hours"] = (certificates.filter(previous=None), issued)
    bucket = TruncMonth if (end - start).days > 62 else TruncDay
    for name in keys:
        qs, field = sources[name]
        qs = qs.filter(
            **{field + "__gte": midnight(start), field + "__lt": midnight(end)}
        )
        aggregates = {"n": Count("pk")}
        if name == "hours":
            aggregates["elapsed"] = Sum(
                F("issued") - F("result__work__receipt__received")
            )
        if grouped:
            rows = list(
                qs.annotate(period=bucket(field, tzinfo=EAT))
                .values("period")
                .annotate(**aggregates)
                .order_by("period")
            )
            series[name] = {
                row["period"].date(): (
                    round(row["elapsed"].total_seconds() / (3600 * row["n"]), 2)
                    if name == "hours"
                    else row["n"]
                )
                for row in rows
            }
        else:
            rows = [qs.aggregate(**aggregates)]
        count = sum(row["n"] for row in rows)
        if name == "hours":
            # Weight by the number of first issues, including across unequal months.
            metrics[name] = (
                round(
                    sum(row["elapsed"].total_seconds() for row in rows)
                    / (3600 * count),
                    2,
                )
                if count
                else None
            )
        else:
            metrics[name] = count
    return metrics, series


def missing(kind, last, now):
    end = latest(kind, now)
    periods = []
    while last is None or end > last:
        start = boundary(kind, end - DAY)
        periods.append((start, end))
        if last is None:
            break
        end = start
    return reversed(periods)


@transaction.atomic
def generate(site_id, now=None):
    site = (
        Site.objects.select_for_update()
        .filter(pk=site_id, active=True, approval__regex=r"\S")
        .first()
    )
    if not site:
        return 0
    now = now or timezone.now()
    created = 0
    for kind in SCHEDULE:
        last = (
            ActivityReport.objects.filter(site=site, kind=kind)
            .order_by("-end")
            .values_list("end", flat=True)
            .first()
        )
        for start, end in missing(kind, last, now):
            totals, _ = calculate(site, start, end)
            ActivityReport.objects.create(
                site=site, kind=kind, start=start, end=end, due=due(end), metrics=totals
            )
            created += 1
    return created
