import base64
from io import BytesIO
from uuid import UUID

import qrcode
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from staff.access import R, restricted
from staff.models import record

from .exports import spreadsheet
from .forms import (
    DecisionForm,
    ExistingSampleForm,
    ReceiptForm,
    SampleForm,
    ScanForm,
    TrackingForm,
)
from .models import Case, Custody, Notice, Receipt, Sample, Sampling

INTAKE = (R.OFFICER, R.RECEPTION, R.SUPERVISOR)
SERVICES = {
    R.AUDIT: [
        ("audit", "Audit evidence", "View the history of a granted case", "file")
    ],
    R.OFFICER: [
        ("new", "Record sampling", "Register field samples for reception", "plus"),
        ("register", "Track samples", "Drafts and registered samples", "list"),
        ("reports", "Find an issued report", "Check current versions", "file"),
    ],
    R.RECEPTION: [
        ("register", "Receive a sample", "Compare arrivals with declarations", "box"),
        ("received", "Received samples", "Verify a scan or print a label", "scan"),
        ("issues", "Discrepancies", "Check items on hold", "alert"),
    ],
    R.SUPERVISOR: [
        ("received", "Review arrivals", "Record a reception decision", "box"),
        ("issues", "Resolve discrepancies", "Inspect differences and holds", "alert"),
    ],
    R.QUALITY: [
        ("imports", "Commodity catalogue", "Inspect staged mappings", "list"),
        ("resources", "Quality registers", "Review evidence and risks", "file"),
    ],
    R.ANALYST: [("runs", "My worksheets", "Assigned laboratory work", "list")],
    R.REVIEW: [("runs", "Review results", "Inspect submitted evidence", "file")],
    R.SIGN: [("runs", "Release reports", "Check reviewed evidence", "file")],
    R.MANAGER: [("summary", "Workload", "Local laboratory totals", "list")],
}


def cases(a):
    qs = Case.objects.filter(policy__site=a.site)
    if a.role == R.OFFICER:
        return qs.filter(owner__user=a.user, owner__site=a.site)
    if a.role in (R.RECEPTION, R.SUPERVISOR):
        return qs.filter(submitted__isnull=False)
    return qs.none()


def samples(a):
    return Sample.objects.filter(case__in=cases(a)).select_related(
        "case", "sampling", "receipt", "receipt__decision"
    )


def search(qs, q):
    if not q:
        return qs
    condition = (
        Q(identifier__icontains=q)
        | Q(case__reference__icontains=q)
        | Q(case__consignment__icontains=q)
        | Q(lot__icontains=q)
        | Q(commodity__icontains=q)
        | Q(service__icontains=q)
    )
    try:
        code = UUID(q)
        condition |= Q(receipt__lab_id=code) | Q(receipt__token=code)
    except ValueError:
        pass
    return qs.filter(condition)


def dashboard(request):
    a = request.assignment
    q = request.GET.get("q", "").strip()[:120]
    services = [
        s
        for s in SERVICES.get(a.role, [])
        if q.casefold() in " ".join(s[1:3]).casefold()
    ]
    work = None
    if a.role in INTAKE:
        work = search(samples(a), q)
        if a.role == R.OFFICER:
            work = work.filter(case__submitted__isnull=False)
        if not q and a.role == R.RECEPTION:
            work = work.filter(receipt__isnull=True)
        if not q and a.role == R.SUPERVISOR:
            work = work.filter(receipt__isnull=False, receipt__decision__isnull=True)
        work = list(work.order_by("case__due", "pk")[:10])
        record(a, a, "Work queue viewed", rows=[s.pk for s in work])
    drafts = (
        cases(a)
        .filter(submitted=None, reference__icontains=q)
        .order_by("-created")[:10]
    )
    return render(
        request, "home.html", dict(services=services, work=work, drafts=drafts, q=q)
    )


@restricted(*INTAKE)
def register(request, tab="expected"):
    a = request.assignment
    q = request.GET.get("q", "").strip()[:120]
    qs = search(samples(a), q)
    if a.role == R.OFFICER and tab == "expected":
        tab = "requests"
        qs = qs.filter(case__submitted__isnull=False)
    if tab == "expected":
        qs = qs.filter(receipt__isnull=True)
    elif tab == "received":
        qs = qs.filter(receipt__isnull=False)
    elif tab == "issues":
        qs = qs.filter(receipt__isnull=False, receipt__decision__isnull=True).exclude(
            receipt__differences=[]
        )
    priority = request.GET.get("priority", "")
    if priority:
        qs = qs.filter(case__priority=priority)
    order = request.GET.get("order", "")
    qs = qs.order_by("-case__created" if order == "recent" else "case__due", "pk")
    params = request.GET.copy()
    params.pop("page", None)
    fmt = params.pop("export", [""])[0]
    if fmt in ("csv", "xlsx"):
        rows = list(qs)
        record(
            a, a, "Register exported", format=fmt, tab=tab, rows=[s.pk for s in rows]
        )
        return spreadsheet(
            fmt,
            a.site,
            f"{tab} {params.urlencode()}",
            ["Reference", "Field code", "Laboratory ID", "Priority", "Due", "Status"],
            (
                (
                    s.case.reference,
                    s.identifier,
                    s.receipt.lab_id if hasattr(s, "receipt") else "",
                    s.case.priority,
                    s.case.due,
                    s.receipt.status
                    if hasattr(s, "receipt")
                    else "Awaiting arrival"
                    if s.case.submitted
                    else "Draft",
                )
                for s in rows
            ),
        )
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    record(a, a, "Register viewed", tab=tab, rows=[s.pk for s in page])
    return render(
        request,
        "register.html",
        dict(
            tab=tab,
            q=q,
            page=page,
            params=params.urlencode(),
            priority=priority,
            order=order,
            drafts=cases(a).filter(submitted=None, reference__icontains=q)
            if tab == "requests"
            else None,
        ),
    )


def edit(request, title, form, button, **context):
    return render(
        request, "edit.html", dict(title=title, form=form, button=button, **context)
    )


def data(request):
    return request.POST if request.method == "POST" else None


def conflict(request):
    return render(request, "conflict.html", status=409)


def pending_sampling(a):
    return Sampling.objects.filter(
        owner=a, policy__site=a.site, sample__isnull=True
    ).order_by("-recorded")


def save_sampling(a, policy, form):
    collection = form.save(commit=False)
    collection.owner = a
    collection.policy = policy
    if Sampling.objects.filter(
        owner=a, identifier=collection.identifier, collected=collection.collected
    ).exists():
        form.add_error(
            "identifier", "This sample ID and collection time are already recorded."
        )
        return None
    collection.save()
    record(a, collection, "Sampling recorded")
    return collection


def attach_sample(a, case, collection, service):
    sample = Sample.objects.create(
        case=case,
        sampling=collection,
        service=service,
        **{
            name: getattr(collection, name)
            for name in (
                "identifier",
                "collected",
                "collection_site",
                "lot",
                "commodity",
                "seal",
                "quantity",
                "unit",
                "condition",
            )
        },
    )
    record(
        a,
        sample,
        "Field sample registered",
        sampling=str(collection.pk),
        case=str(case.pk),
    )


@restricted(R.OFFICER)
def new(request, pk=None):
    """Register a sample for reception, including collections saved before the change."""
    a = request.assignment
    policy = a.policy()
    if not policy or not policy.services:
        return render(request, "blocked.html")
    collection = None
    pending = []
    if pk:
        collection = get_object_or_404(
            pending_sampling(a).select_for_update(of=("self",)), pk=pk
        )
        record(a, collection, "Sampling reopened")
        form = ExistingSampleForm(data(request), policy=policy)
    else:
        pending = list(pending_sampling(a))
        record(
            a, a, "Incomplete sampling viewed", rows=[str(row.pk) for row in pending]
        )
        form = SampleForm(data(request), policy=policy)
    tracking = TrackingForm(data(request))
    if form.is_valid() and tracking.is_valid():
        case = tracking.save(commit=False)
        case.owner = a
        case.policy = policy
        if Case.objects.filter(
            owner=a, kind=case.kind, reference=case.reference
        ).exists():
            tracking.add_error(
                "reference", "Reference already recorded. Open the existing record."
            )
        else:
            saved = collection or save_sampling(a, policy, form)
            if saved:
                if "draft" not in request.POST:
                    case.submitted = timezone.now()
                case.save()
                attach_sample(a, case, saved, form.cleaned_data["service"])
                record(
                    a,
                    case,
                    "Sampling registered" if case.submitted else "Sampling draft saved",
                    version=case.revision,
                )
                if case.submitted:
                    messages.success(
                        request, "Sampling saved. Awaiting physical receipt."
                    )
                return redirect("detail", case.pk)
    return edit(
        request,
        "Sampling",
        form,
        "Save sampling for reception",
        tracking=tracking,
        pending_sampling=pending,
        collection=collection,
    )


def draft(request, pk):
    case = get_object_or_404(
        cases(request.assignment).select_for_update(), pk=pk, submitted=None
    )
    record(request.assignment, case, "Draft opened")
    if request.method == "POST" and (
        str(case.revision) != request.POST.get("revision")
        or case.policy != request.assignment.policy()
    ):
        return None
    return case


@restricted(R.OFFICER)
def add(request, pk):
    case = draft(request, pk)
    if not case:
        return conflict(request)
    a = request.assignment
    available = pending_sampling(a)
    collection = None
    pending = []
    if "sampling" in request.GET:
        try:
            key = UUID(request.GET["sampling"])
        except ValueError:
            raise PermissionDenied from None
        collection = get_object_or_404(
            available.select_for_update(of=("self",)), pk=key
        )
        record(a, collection, "Sampling opened for draft")
        form = ExistingSampleForm(data(request), policy=case.policy)
    else:
        pending = list(available)
        record(
            a,
            a,
            "Incomplete sampling viewed",
            rows=[str(row.pk) for row in pending],
        )
        form = SampleForm(data(request), policy=case.policy)
    if form.is_valid():
        identifier = (
            collection.identifier if collection else form.cleaned_data["identifier"]
        )
        if case.samples.filter(identifier=identifier).exists():
            form.add_error(None, "This field code is already declared.")
        else:
            saved = collection or save_sampling(a, case.policy, form)
            if saved:
                attach_sample(a, case, saved, form.cleaned_data["service"])
                case.revision += 1
                case.save()
                return redirect("detail", pk)
    return edit(
        request,
        "Add field sample",
        form,
        "Save and review",
        case=case,
        pending_sampling=pending,
        collection=collection,
    )


@restricted(*INTAKE)
def detail(request, pk):
    a = request.assignment
    case = get_object_or_404(cases(a), pk=pk)
    record(a, case, "Sample record viewed")
    items = list(samples(a).filter(case=case).order_by("pk"))
    for item in items:
        item.can_decide = (
            hasattr(item, "receipt")
            and a.role == R.SUPERVISOR
            and a.user_id not in (item.receipt.receiver.user_id, case.owner.user_id)
        )
    from science.models import Work

    for item in items:
        if hasattr(item, "receipt"):
            item.timeline = Work.objects.filter(
                receipt=item.receipt, run__site=a.site
            ).order_by("pk")
    return render(request, "case.html", dict(case=case, items=items))


@require_POST
@restricted(R.OFFICER)
def submit(request, pk):
    case = draft(request, pk)
    if not case or case.due < timezone.localdate() or not case.samples.exists():
        return conflict(request)
    case.submitted = timezone.now()
    case.save()
    record(request.assignment, case, "Sampling registered")
    messages.success(request, "Sampling registered. Physical arrival still pending.")
    return redirect("detail", pk)


@restricted(R.RECEPTION)
def receive(request, pk):
    a = request.assignment
    s = get_object_or_404(
        Sample.objects.select_for_update().filter(case__in=cases(a)), pk=pk
    )
    if Receipt.objects.filter(sample=s).exists():
        messages.info(request, "Receipt already confirmed. No changes made.")
        return redirect("detail", s.case_id)
    form = ReceiptForm(data(request), policy=s.case.policy)
    if form.is_valid():
        r = form.save(commit=False)
        r.receiver = a
        r.sample = s
        r.differences = [
            k
            for k in ("identifier", "seal", "quantity", "unit", "condition")
            if getattr(r, k) != getattr(s, k)
        ]
        r.save()
        Custody.objects.create(
            receipt=r,
            actor=a,
            at=r.received,
            location=r.location,
            reason="Physical receipt",
        )
        record(a, r, "Physical receipt and custody started", differences=r.differences)
        messages.success(request, "Physical receipt confirmed. Awaiting disposition.")
        return redirect("detail", s.case_id)
    record(a, s, "Declaration viewed")
    return edit(request, "Receive a sample", form, "Confirm physical receipt", sample=s)


def locked_receipt(a, pk):
    return get_object_or_404(
        Receipt.objects.select_for_update().filter(sample__case__in=cases(a)), pk=pk
    )


@restricted(R.SUPERVISOR)
def decide(request, pk):
    a = request.assignment
    r = locked_receipt(a, pk)
    if hasattr(r, "decision") or a.user_id in (
        r.receiver.user_id,
        r.sample.case.owner.user_id,
    ):
        raise PermissionDenied
    form = DecisionForm(data(request))
    if form.is_valid():
        d = form.save(commit=False)
        if r.differences and d.outcome == "accept":
            form.add_error(
                "outcome", "Differences require qualified acceptance or rejection."
            )
        else:
            d.officer = a
            d.receipt = r
            d.save()
            Notice.objects.create(case=r.sample.case, decision=d)
            record(a, r, d.get_outcome_display(), d.reason, authority=a.authority)
            return redirect("detail", r.sample.case_id)
    record(a, r, "Disposition evidence viewed")
    return edit(
        request, "Review receipt", form, "Record decision", sample=r.sample, receipt=r
    )


@restricted(R.RECEPTION)
def scan(request, pk):
    a = request.assignment
    r = locked_receipt(a, pk)
    form = ScanForm(data(request), policy=r.sample.case.policy)
    if form.is_valid():
        dest = form.cleaned_data["destination"]
        reason = form.cleaned_data["reason"]
        if form.cleaned_data["token"] != r.token:
            record(a, r, "Scan refused")
            form.add_error(
                "token", "Unknown, wrong-site or mismatched code. No movement recorded."
            )
        elif dest and not reason:
            form.add_error("reason", "Give a reason for the movement.")
        elif dest and not r.eligible:
            form.add_error("destination", "Movement blocked by disposition or hold.")
        elif dest and request.POST.get("last") != str(r.history.latest("pk").pk):
            return conflict(request)
        else:
            if dest:
                Custody.objects.create(receipt=r, actor=a, location=dest, reason=reason)
            record(
                a,
                r,
                "Storage movement" if dest else "Scan verified",
                reason,
                location=dest,
            )
            messages.success(
                request,
                "Movement confirmed."
                if dest
                else "Scan matched. No movement recorded.",
            )
            return redirect("detail", r.sample.case_id)
    record(a, r, "Scan screen opened")
    return edit(
        request,
        "Verify a scan",
        form,
        "Verify code",
        receipt=r,
        last=r.history.latest("pk").pk,
    )


@require_POST
@restricted(R.RECEPTION)
def label(request, pk):
    a = request.assignment
    r = locked_receipt(a, pk)
    out = BytesIO()
    qrcode.make(str(r.token)).save(out, format="PNG")
    record(a, r, "Label issued or reprinted")
    return render(
        request,
        "label.html",
        {"r": r, "png": base64.b64encode(out.getvalue()).decode()},
    )


@restricted(R.OFFICER)
def revise(request, pk):
    a = request.assignment
    case = draft(request, pk)
    if not case:
        return conflict(request)
    form = TrackingForm(data(request), instance=case)
    if form.is_valid():
        if (
            Case.objects.filter(
                owner=case.owner, kind=case.kind, reference=case.reference
            )
            .exclude(pk=case.pk)
            .exists()
        ):
            form.add_error("reference", "This reference is already recorded.")
        else:
            case.revision += 1
            form.save()
            record(
                a,
                case,
                "Draft revised",
                version=case.revision,
                fields={k: str(v) for k, v in form.cleaned_data.items()},
            )
            return redirect("detail", pk)
    return edit(request, "Edit tracking details", form, "Save changes", case=case)


@restricted(R.AUDIT)
def audit(request):
    from .models import EvidenceGrant

    a = request.assignment
    grants = EvidenceGrant.objects.filter(
        assignment=a,
        revoked=False,
        expires__gt=timezone.now(),
        case__policy__site=a.site,
    ).exclude(authority="")
    record(a, a, "Evidence grants viewed")
    return render(request, "audit.html", dict(grants=grants))


@restricted(R.AUDIT)
def reconstruction(request, pk):
    from django import forms

    from science.models import Work
    from staff.models import Event

    from .models import EvidenceGrant

    a = request.assignment
    grant = get_object_or_404(
        EvidenceGrant,
        assignment=a,
        case_id=pk,
        case__policy__site=a.site,
        revoked=False,
        expires__gt=timezone.now(),
        authority__regex=r"\S",
    )

    class Cutoff(forms.Form):
        at = forms.DateTimeField(
            label="Evidence as of (EAT)",
            widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
        )

    form = Cutoff(request.GET or None)
    entries = []
    if form.is_valid():
        cutoff = min(form.cleaned_data["at"], timezone.now())
        targets = {f"intake.Case:{grant.case_id}"}
        for s in grant.case.samples.all():
            targets.add(f"intake.Sample:{s.pk}")
            if hasattr(s, "receipt"):
                targets.add(f"intake.Receipt:{s.receipt.pk}")
                for w in Work.objects.filter(receipt=s.receipt, run__site=a.site):
                    targets.update([f"science.Work:{w.pk}", f"science.Run:{w.run_id}"])
                    if hasattr(w, "result"):
                        targets.add(f"science.Result:{w.result.pk}")
                        if hasattr(w.result, "certificate"):
                            targets.add(
                                f"science.Certificate:{w.result.certificate.pk}"
                            )
        entries = Event.objects.filter(
            site=a.site, target__in=targets, at__lte=cutoff
        ).order_by("at", "pk")
    record(a, grant.case, "Scoped audit viewed", grant=grant.pk)
    return render(
        request, "audit.html", dict(form=form, entries=entries, case=grant.case)
    )
