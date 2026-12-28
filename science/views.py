import hashlib
from datetime import timedelta
from uuid import uuid4

from django import forms
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from intake.models import Receipt
from intake.views import cases, data, edit
from staff.access import R, BlockedOperation, restricted
from staff.date_widgets import EventTimeInput
from staff.models import record

from . import integrity
from .models import (
    Certificate,
    Check,
    CorrectiveAction,
    Resource,
    Result,
    Review,
    Run,
    Work,
)
from .operations import authorise, check_run, quarantine, require
from .quality import TechnicalEvidence, calibration_covers, complete


class Submission(TechnicalEvidence, forms.ModelForm):
    identifiers_checked = forms.BooleanField(
        label="I verified the sample, test, method, equipment and material lot against this assignment."
    )

    class Meta:
        model = Result
        fields = [
            "started",
            "finished",
            "observation",
            "raw",
            "value",
            "unit",
            "qualifier",
            "calculation_version",
            "deviation",
            "conditions",
            "uncertainty",
            "conformity",
            "specification",
            "decision_rule",
            "statement",
        ]
        labels = {
            "raw": "Original evidence file",
            "value": "Result",
            "qualifier": "Result qualifier",
            "observation": "Observations",
        }
        widgets = {name: EventTimeInput() for name in ("started", "finished")}

    def __init__(self, *args, work, **kwargs):
        self.work = work
        super().__init__(*args, **kwargs)

    def clean(self):
        d = super().clean()
        begin, end = d.get("started"), d.get("finished")
        if end and not calibration_covers(self.work.run, end):
            self.add_error(
                "finished",
                "The calibration recorded at assignment must cover the work through completion. Refer to Quality.",
            )
        if begin and begin < self.work.run.created.replace(second=0, microsecond=0):
            self.add_error("started", "Work cannot start before assignment.")
        if begin and begin > timezone.now():
            self.add_error("started", "Work cannot start in the future.")
        if end and (end > timezone.now() or (begin and end < begin)):
            self.add_error("finished", "Completion must be between the start and now.")
        return d


class ReviewForm(forms.ModelForm):
    evidence_checked = forms.BooleanField(
        label="I independently checked original evidence, traceability, QC, calculations, units, uncertainty, deviations and any conformity decision against the agreed rule."
    )
    approved = forms.TypedChoiceField(
        choices=[
            ("", "Choose a decision"),
            ("return", "Return for correction"),
            ("approve", "Approve"),
        ],
        coerce=lambda s: s == "approve",
    )

    class Meta:
        model = Review
        fields = ["approved", "reason"]


class CheckForm(forms.ModelForm):
    passed = forms.TypedChoiceField(
        choices=[
            ("", "Choose a decision"),
            ("fail", "Critical failure"),
            ("pass", "Pass"),
        ],
        coerce=lambda s: s == "pass",
    )

    class Meta:
        model = Check
        fields = ["passed", "reason"]


class Reason(forms.Form):
    reason = forms.CharField(max_length=1200, widget=forms.Textarea)


class PublishForm(Reason):
    confirm = forms.BooleanField(
        label="I authorise publication of this reviewed version to the permitted recipients in LIMS."
    )


@restricted(R.QUALITY)
def resources(request):
    a = request.assignment
    record(a, a, "Quality registers viewed")
    return render(
        request,
        "resources.html",
        dict(
            resources=Resource.objects.filter(site=a.site),
            runs=Run.objects.filter(site=a.site),
            actions=CorrectiveAction.objects.filter(site=a.site),
            now=timezone.now(),
        ),
    )


@restricted(R.QUALITY)
def block(request, pk):
    a = request.assignment
    resource = get_object_or_404(Resource, site=a.site, pk=pk)
    form = Reason(data(request))
    if form.is_valid():
        quarantine(a, pk, form.cleaned_data["reason"])
        return redirect("resources")
    return edit(
        request, "Block resource · " + resource.code, form, "Block and hold linked runs"
    )


@restricted(R.QUALITY)
def qc(request, pk):
    a = request.assignment
    run = get_object_or_404(Run.objects.select_for_update(), site=a.site, pk=pk)
    form = CheckForm(data(request))
    if form.is_valid():
        check_run(a, run, **form.cleaned_data)
        return redirect("resources")
    return edit(request, "Record quality check", form, "Record check", run=run)


def assigned(a):
    work = Work.objects.filter(
        run__site=a.site, receipt__sample__case__policy__site=a.site, revision=None
    )
    from django.db.models import Exists, OuterRef

    from .models import Grant

    now = timezone.now()
    delegated = Grant.objects.filter(
        assignment=a,
        method=OuterRef("run__method_id"),
        instrument=OuterRef("run__instrument_id"),
        matrix=OuterRef("receipt__sample__commodity"),
        service=OuterRef("receipt__sample__service"),
        starts__lte=now,
        until__gt=now,
        suspended=False,
    ).exclude(evidence="")
    work = work.filter(Exists(delegated))
    if a.role == R.ANALYST:
        return work.filter(run__analyst=a)
    if a.role == R.REVIEW:
        return work.filter(result__isnull=False, result__review=None).exclude(
            result__author__user=a.user
        )
    if a.role == R.SIGN:
        return work.filter(
            result__review__approved=True, result__certificate=None
        ).exclude(
            Q(result__author__user=a.user) | Q(result__review__reviewer__user=a.user)
        )
    return work.none()


@restricted(R.ANALYST, R.REVIEW, R.SIGN)
def runs(request):
    a = request.assignment
    work = list(assigned(a))
    record(a, a, "Worksheet register viewed", rows=[w.pk for w in work])
    issued = (
        Certificate.objects.filter(signer=a, withdrawal=None, replacement=None)
        if a.role == R.SIGN
        else None
    )
    return render(request, "runs.html", {"work": work, "issued": issued})


@restricted(R.ANALYST, R.REVIEW, R.SIGN)
def worksheet(request, pk):
    a = request.assignment
    w = get_object_or_404(assigned(a).select_for_update(of=("self",)), pk=pk)
    if hasattr(w, "result"):
        if request.method == "POST":
            fields = sorted(
                set(integrity.FIELDS).intersection(request.POST)
                | ({"raw"} if request.FILES else set())
            )
            if a.role == R.ANALYST or fields:
                raise BlockedOperation(
                    w.result,
                    integrity.BLOCKED,
                    "Write to a submitted worksheet",
                    fields=fields,
                )
        integrity.verify_record(w.result)
    record(a, w, "Worksheet viewed")
    if a.role == R.SIGN:
        from .reporting import issue, scopes

        form = PublishForm(data(request)) if scopes(w).count() == 1 else None
        if form and form.is_valid():
            from django.contrib import messages

            cert = issue(a, w, form.cleaned_data["reason"])
            messages.success(
                request,
                f"Published in LIMS · Certificate {cert.pk}. External delivery remains unconfirmed.",
            )
            return redirect("runs")
        return render(request, "evidence.html", {"w": w, "form": form})
    if a.role == R.ANALYST and hasattr(w, "result"):
        return render(request, "evidence.html", {"w": w})
    if a.role == R.ANALYST:
        form = Submission(data(request), request.FILES or None, work=w)
        if form.is_valid():
            authorise(a, w)
            result = form.save(commit=False)
            result.work = w
            result.author = a
            result.digest = hashlib.sha256(result.raw.read()).hexdigest()
            result.raw.seek(0)
            result.raw.name = uuid4().hex
            result.save()
            record(
                a,
                result,
                integrity.SUBMITTED,
                sha256=result.digest,
                result_v1=integrity.fingerprint(result),
            )
            return redirect("runs")
    else:
        form = ReviewForm(data(request))
        if form.is_valid():
            authorise(a, w)
            if form.cleaned_data["approved"] and not complete(w.result):
                form.add_error(
                    "approved",
                    "Check technical evidence, work times and calibration coverage. Return for correction.",
                )
                return render(request, "evidence.html", {"w": w, "form": form})
            require(w.result.author.user_id != a.user_id)
            integrity.verify_result(w.result)
            review = form.save(commit=False)
            review.result = w.result
            review.reviewer = a
            review.save()
            record(
                a,
                w.result,
                "Reviewed" if review.approved else "Returned",
                review.reason,
                review=review.pk,
            )
            return redirect("runs")
    return render(request, "evidence.html", {"w": w, "form": form})


def permitted_reports(a):
    if a.role == R.CLIENT:
        from intake.clients import grants

        return Certificate.objects.filter(
            result__work__receipt__sample__case__in=grants(a).values("case_id")
        )

    return Certificate.objects.filter(result__work__receipt__sample__case__in=cases(a))


@restricted(R.OFFICER)
def reports(request):
    a = request.assignment
    q = request.GET.get("q", "").strip()[:80]
    rows = list(
        permitted_reports(a)
        .filter(
            Q(id__icontains=q)
            | Q(result__work__receipt__sample__case__reference__icontains=q)
        )
        .order_by("-issued")
    )
    record(a, a, "Report register viewed", rows=[str(c.pk) for c in rows])
    return render(request, "reports.html", dict(rows=rows, q=q))


@restricted(R.OFFICER, R.CLIENT)
def download(request, pk):
    a = request.assignment
    cert = get_object_or_404(
        permitted_reports(a).select_for_update(of=("self",)),
        pk=pk,
        withdrawal=None,
        replacement=None,
        impacts=None,
    )
    integrity.verify_result(cert.result)
    integrity.verify_certificate(cert)
    inline = request.GET.get("view") == "1"
    disposition = "inline" if inline else "attachment"
    record(
        a,
        cert,
        "Current certificate viewed" if inline else "Current certificate downloaded",
        sha256=cert.digest,
    )
    return HttpResponse(
        bytes(cert.pdf),
        content_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{cert.pk}.pdf"'},
    )


@restricted(R.MANAGER)
def summary(request):
    from staff.models import Activation

    a = request.assignment
    now = timezone.now()
    qs = Receipt.objects.filter(sample__case__policy__site=a.site)
    from django.db.models import Avg, F

    first = Certificate.objects.filter(result__work__receipt__in=qs, previous=None)
    elapsed = first.aggregate(
        duration=Avg(F("issued") - F("result__work__receipt__received"))
    )["duration"]
    record(a, a, "Workload viewed")
    return render(
        request,
        "summary.html",
        dict(
            count=qs.count(),
            waiting=qs.filter(decision=None).count(),
            at=now,
            elapsed=elapsed,
            statistics=Activation.permits(a.site, "statistics"),
        ),
    )


@restricted(R.SUPERVISOR)
def allocate(request, pk):
    from staff.models import Assignment

    from .models import Grant
    from .operations import require

    a = request.assignment
    receipt = get_object_or_404(
        Receipt.objects.select_for_update(), pk=pk, sample__case__in=cases(a)
    )
    require(receipt.eligible)
    sample = receipt.sample
    now = timezone.now()
    grants = Grant.objects.filter(
        assignment__site=a.site,
        assignment__role=R.ANALYST,
        assignment__revoked=False,
        assignment__starts__lte=now,
        assignment__ends__gt=now,
        assignment__user__is_active=True,
        service=sample.service,
        matrix=sample.commodity,
        starts__lte=now,
        until__gt=now,
        suspended=False,
    ).exclude(evidence="")
    assets = Resource.objects.filter(
        site=a.site, status="current", valid_from__lte=now, until__gt=now
    ).exclude(evidence="")
    grants = grants.filter(
        method__in=assets.filter(kind="method"),
        instrument__in=assets.filter(kind="instrument"),
    )

    class Authority(forms.ModelChoiceField):
        def label_from_instance(self, g):
            return f"{g.assignment.user.get_username()} · {g.method.code} {g.method.version} · {g.instrument.code} {g.instrument.version}"

    class Lot(forms.ModelChoiceField):
        def label_from_instance(self, r):
            return f"{r.code} · {r.version}"

    class Allocation(forms.Form):
        def clean_grant(self):
            from .models import EquipmentEntry

            grant = self.cleaned_data["grant"]
            entry = EquipmentEntry.objects.filter(
                equipment__resource=grant.instrument,
                kind="calibration",
                date__lte=timezone.localdate(),
            ).first()
            if (
                not entry
                or entry.outcome != "pass"
                or entry.malfunction
                or not entry.next_due
                or entry.next_due <= timezone.localdate()
                or not entry.reference.strip()
            ):
                raise forms.ValidationError(
                    "A satisfactory calibration record covering today is required. Refer to Quality."
                )
            return grant

        grant = Authority(queryset=grants, label="Analyst, method and equipment")
        lot = Lot(queryset=assets.filter(kind="lot"))
        reason = forms.CharField(label="Assignment or repeat reason", max_length=240)

    previous = (
        Work.objects.select_for_update(of=("self",))
        .filter(receipt=receipt, revision=None)
        .first()
    )
    form = Allocation(data(request))
    if form.is_valid():
        require(request.POST.get("last") == str(previous.pk if previous else ""))
        g = form.cleaned_data["grant"]
        require(
            Assignment.available(g.assignment.user).filter(pk=g.assignment_id).exists()
        )
        run = Run.objects.create(
            site=a.site,
            analyst=g.assignment,
            method=g.method,
            instrument=g.instrument,
            lot=form.cleaned_data["lot"],
        )
        work = Work.objects.create(
            run=run,
            receipt=receipt,
            previous=previous,
            reason=form.cleaned_data["reason"],
        )
        record(
            a,
            work,
            "Repeat assigned" if previous else "Work assigned",
            work.reason,
            grant=g.pk,
            run=run.pk,
        )
        return redirect("detail", sample.case_id)
    record(a, receipt, "Assignment evidence viewed")
    return edit(
        request,
        "Assign repeat" if previous else "Assign work",
        form,
        "Assign worksheet",
        receipt=receipt,
        allocation=True,
        last=previous.pk if previous else "",
    )


@restricted(R.SIGN)
def withdrawals(request, pk):
    from .reporting import withdraw

    a = request.assignment
    cert = get_object_or_404(
        Certificate, pk=pk, signer=a, withdrawal=None, replacement=None
    )
    form = Reason(data(request))
    if form.is_valid():
        withdraw(a, pk, form.cleaned_data["reason"])
        return redirect("runs")
    record(a, cert, "Withdrawal opened")
    return edit(request, "Withdraw certificate", form, "Withdraw")


@restricted(R.QUALITY)
def resource_new(request):
    a = request.assignment

    class Register(forms.ModelForm):
        class Meta:
            model = Resource
            fields = ["kind", "code", "version", "evidence", "valid_from", "until"]

        def clean(self):
            values = super().clean()
            if (
                values.get("valid_from")
                and values.get("until")
                and values["until"] <= values["valid_from"]
            ):
                self.add_error("until", "End must follow the effective time.")
            if (
                all(key in values for key in ("kind", "code", "version"))
                and Resource.objects.filter(
                    site=a.site,
                    kind=values["kind"],
                    code=values["code"],
                    version=values["version"],
                ).exists()
            ):
                self.add_error("version", "This version exists.")
            return values

    form = Register(data(request))
    if form.is_valid():
        item = form.save(commit=False)
        item.site = a.site
        item.save()
        record(a, item, "Resource registered pending approval")
        return redirect("resources")
    return edit(request, "Register a resource", form, "Save as unverified")


@restricted(R.QUALITY)
def capa(request):
    from staff.models import Assignment

    a = request.assignment

    class Action(forms.ModelForm):
        class Meta:
            model = CorrectiveAction
            fields = [
                "finding",
                "containment",
                "cause",
                "action",
                "owner",
                "due",
                "evidence",
            ]
            widgets = {"due": forms.DateInput(attrs={"type": "date"})}

    form = Action(data(request))
    now = timezone.now()
    form.fields["owner"].queryset = Assignment.objects.filter(
        site=a.site,
        role=R.QUALITY,
        starts__lte=now,
        ends__gt=now,
        revoked=False,
        user__is_active=True,
    ).exclude(authority="")
    form.fields["owner"].label_from_instance = lambda x: x.user.get_username()
    if form.is_valid():
        item = form.save(commit=False)
        item.site = a.site
        item.save()
        record(a, item, "Corrective action opened")
        return redirect("resources")
    return edit(request, "Corrective action", form, "Open action")


@restricted(R.QUALITY)
def close(request, pk):
    a = request.assignment
    action = get_object_or_404(
        CorrectiveAction.objects.select_for_update(), site=a.site, pk=pk, closed=None
    )
    require(a.user_id != action.owner.user_id)
    form = Reason(data(request))
    form.fields["reason"].label = "Effectiveness check and evidence reference"
    if form.is_valid():
        action.effectiveness = form.cleaned_data["reason"]
        action.closed = timezone.now()
        action.save(update_fields=["effectiveness", "closed"])
        record(
            a, action, "Effectiveness verified and action closed", action.effectiveness
        )
        return redirect("resources")
    record(a, action, "Corrective action viewed")
    return edit(
        request,
        "Verify corrective action",
        form,
        "Confirm effectiveness and close",
        action=action,
    )


@restricted(R.MANAGER)
def statistics(request):
    from staff.models import Activation

    from .models import AggregateDraft

    a = request.assignment
    require(Activation.permits(a.site, "statistics"))

    class Period(forms.Form):
        month = forms.DateField(
            label="First day of completed month",
            widget=forms.DateInput(
                attrs={
                    "type": "date",
                    "max": (
                        timezone.localdate().replace(day=1) - timedelta(days=1)
                    ).isoformat(),
                }
            ),
        )

        def clean_month(self):
            value = self.cleaned_data["month"]
            if value.day != 1 or value >= timezone.localdate().replace(day=1):
                raise forms.ValidationError(
                    "Choose the first day of a completed month."
                )
            return value

    form = Period(data(request))
    if form.is_valid():
        month = form.cleaned_data["month"]
        total = Receipt.objects.filter(
            sample__case__policy__site=a.site,
            received__year=month.year,
            received__month=month.month,
        ).count()
        draft = AggregateDraft.objects.create(
            site=a.site,
            author=a,
            month=month,
            received=total,
            definition="Physical receipts in the selected EAT month",
            exclusions="Unreceived declarations",
        )
        record(a, draft, "Private aggregate prepared")
        return redirect("statistics")
    record(a, a, "Private aggregates viewed")
    return render(
        request,
        "statistics.html",
        dict(
            form=form,
            drafts=AggregateDraft.objects.filter(site=a.site).order_by("-created"),
        ),
    )
