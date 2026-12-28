"""Route staff to their next authorised action on the original records."""

import hashlib

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_safe

from intake.views import INTAKE, pending_sampling, samples, search
from science.models import Work
from science.operations import require
from science.views import assigned
from staff.access import R, restricted
from staff.models import record

ROLES = (*INTAKE, R.QUALITY, R.ANALYST, R.REVIEW, R.SIGN)


def state(w):
    if hasattr(w.receipt, "disposal"):
        return "Disposed"
    if w.run.held or not w.receipt.eligible:
        return "On hold"
    if not hasattr(w, "result"):
        return (
            "Awaiting result"
            if w.run.checks.filter(passed=True).exists()
            else "Awaiting quality check"
        )
    result = w.result
    if not hasattr(result, "review"):
        return "Technical review"
    if not result.review.approved:
        return "Returned for correction"
    if not hasattr(result, "certificate"):
        return "Awaiting signatory"
    cert = result.certificate
    if hasattr(cert, "withdrawal"):
        return "Withdrawn"
    if cert.impacts.exists():
        return "Under assessment"
    if hasattr(cert, "replacement"):
        return "Superseded"
    return "Published in LIMS"


def intake_row(a, s):
    action, href = "View sample", reverse("detail", args=[s.case_id])
    r = getattr(s, "receipt", None)
    status = "Awaiting receipt" if s.case.submitted else "Draft"
    if not r:
        if a.role == R.RECEPTION:
            action, href = "Receive sample", reverse("receive", args=[s.pk])
    else:
        status = r.status
        if not hasattr(r, "decision"):
            if a.role == R.SUPERVISOR and a.user_id not in (
                r.receiver.user_id,
                s.case.owner.user_id,
            ):
                action, href = "Review receipt", reverse("decide", args=[r.pk])
        elif hasattr(r, "disposal"):
            status = "Disposed"
        elif r.eligible:
            w = (
                Work.objects.filter(run__site=a.site, receipt=r, revision=None)
                .select_related("run", "result__review", "result__certificate")
                .first()
            )
            status = state(w) if w else "Awaiting assignment"
            if a.role == R.SUPERVISOR and (
                not w
                or status == "Returned for correction"
                or (w.run.held and not hasattr(w, "result"))
            ):
                action, href = (
                    "Assign work" if not w else "Assign repeat",
                    reverse("allocate", args=[r.pk]),
                )
            elif status == "Published in LIMS" and a.role == R.SUPERVISOR:
                action, href = (
                    "Check retention",
                    reverse("disposal") + "?q=" + str(r.lab_id),
                )
            elif status == "Published in LIMS" and a.role == R.OFFICER:
                action, href = (
                    "View report",
                    reverse("download", args=[w.result.certificate.pk]) + "?view=1",
                )
        elif r.decision.outcome != "reject":
            status = "On hold"
    return {
        "reference": s.case.reference,
        "sample": s,
        "lab": r.lab_id if r else None,
        "status": status,
        "action": action,
        "href": href,
    }


@restricted(*ROLES)
@require_safe
def queue(request):
    a = request.assignment
    q = request.GET.get("q", "").strip()[:100]
    if a.role in INTAKE:
        qs = search(samples(a), q).order_by("case__due", "pk")
    else:
        if a.role == R.QUALITY:
            qs = Work.objects.filter(
                run__site=a.site,
                receipt__sample__case__policy__site=a.site,
                revision=None,
            )
        else:
            qs = assigned(a)
        if q:
            qs = qs.filter(
                Q(receipt__lab_id__icontains=q)
                | Q(receipt__sample__service__icontains=q)
                | Q(run__instrument__code__icontains=q)
                | Q(receipt__sample__commodity__icontains=q)
            )
        qs = qs.select_related(
            "receipt__sample__case",
            "run__instrument",
            "run__method",
            "result__review",
            "result__certificate",
        ).order_by("receipt__sample__case__due", "pk")
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    rows = []
    for item in page:
        if a.role in INTAKE:
            rows.append(intake_row(a, item))
        else:
            qc = a.role == R.QUALITY
            rows.append(
                {
                    "sample": item.receipt.sample,
                    "lab": item.receipt.lab_id,
                    "run": item.run,
                    "status": state(item),
                    "action": "Record QC" if qc else "Open worksheet",
                    "href": reverse("qc", args=[item.run_id])
                    if qc
                    else reverse("worksheet", args=[item.pk]),
                }
            )
    pending = []
    if a.role == R.OFFICER:
        unlinked = pending_sampling(a)
        if q:
            unlinked = unlinked.filter(
                Q(identifier__icontains=q)
                | Q(commodity__icontains=q)
                | Q(lot__icontains=q)
            )
        pending = list(unlinked)
    record(
        a,
        a,
        "Lab work viewed",
        rows=[item.pk for item in page],
        sampling=[str(item.pk) for item in pending],
    )
    return render(
        request,
        "work_queue.html",
        {"page": page, "rows": rows, "q": q, "pending_sampling": pending},
    )


@restricted(R.ANALYST, R.REVIEW, R.SIGN)
@require_safe
def raw_evidence(request, pk):
    a = request.assignment
    work = get_object_or_404(assigned(a), pk=pk, result__isnull=False)
    with work.result.raw.open("rb") as source:
        data = source.read()
    require(hashlib.sha256(data).hexdigest() == work.result.digest)
    record(a, work.result, "Worksheet evidence downloaded", sha256=work.result.digest)
    return HttpResponse(
        data,
        content_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="evidence-{work.pk}.bin"'
        },
    )
