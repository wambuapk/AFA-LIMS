"""All scientific writes require a live assignment and a locked transaction."""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from staff.models import Assignment, Role, record

from .models import Certificate, Check, Delivery, Grant, Impact, Resource, Run


def require(condition):
    if not condition:
        raise PermissionDenied


def authorise(a, work):
    run = Run.objects.select_for_update().get(pk=work.run_id)
    receipt = work.receipt.__class__.objects.select_for_update().get(pk=work.receipt_id)
    s = receipt.sample
    now = timezone.now()
    require(
        receipt.eligible
        and s.case.policy.site_id == a.site_id == run.site_id
        and not run.held
        and not hasattr(work, "revision")
    )
    require(run.analyst.site_id == run.site_id and run.analyst.role == Role.ANALYST)
    for kind, key in (
        ("instrument", run.instrument_id),
        ("lot", run.lot_id),
        ("method", run.method_id),
    ):
        require(
            Resource.objects.select_for_update()
            .filter(
                pk=key,
                kind=kind,
                site=a.site,
                status="current",
                valid_from__lte=now,
                until__gt=now,
            )
            .exclude(evidence="")
            .exists()
        )
    require(
        Grant.objects.select_for_update()
        .filter(
            assignment=a,
            method=run.method,
            instrument=run.instrument,
            service=s.service,
            matrix=s.commodity,
            starts__lte=now,
            until__gt=now,
            suspended=False,
        )
        .exclude(evidence="")
        .exists()
    )
    require(
        run.checks.filter(passed=True).exists()
        and not run.checks.filter(passed=False).exists()
    )
    require(
        s.service in s.case.policy.services
        and Assignment.available(a.user).filter(pk=a.pk).exists()
    )


def check_run(a, run, passed, reason):
    check = Check.objects.create(run=run, officer=a, passed=passed, reason=reason)
    if not passed:
        run.held = True
        run.save(update_fields=["held"])
        for cert in Certificate.objects.filter(result__work__run=run):
            Impact.objects.create(certificate=cert, qc=check)
            Delivery.objects.get_or_create(certificate=cert, action="impact")
            record(a, cert, "Impact assessment required", reason, check=check.pk)
    record(a, run, "QC passed" if passed else "Critical hold", reason, check=check.pk)
    return check


@transaction.atomic
def quarantine(a, resource_id, reason):
    require(
        reason.strip()
        and Assignment.available(a.user).filter(pk=a.pk, role=Role.QUALITY).exists()
    )
    resource = Resource.objects.select_for_update().get(site=a.site, pk=resource_id)
    resource.status = "recalled" if resource.kind == "lot" else "blocked"
    resource.save(update_fields=["status"])
    record(a, resource, "Resource blocked", reason)
    for run in (
        Run.objects.select_for_update()
        .filter(
            Q(lot=resource) | Q(method=resource) | Q(instrument=resource), site=a.site
        )
        .order_by("pk")
    ):
        check_run(a, run, False, reason)
