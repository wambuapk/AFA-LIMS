"""Internal, site-scoped aggregate reports and a separate ICT console."""

import csv
from datetime import date, timedelta
from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_safe
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from staff.access import R, restricted
from staff.models import ActivityReport, Assignment, record
from staff.reporting import (
    DAY,
    EAT,
    LABELS,
    SCHEDULE,
    calculate,
    due,
    generate,
    latest,
    upcoming,
)

READERS = (R.ANALYST, R.SUPERVISOR, R.MANAGER)
HIGHLIGHTS = {
    "received": ("package-check", "blue"),
    "results": ("microscope", "violet"),
    "issued": ("file-check-2", "green"),
    "failed_qc": ("shield-alert", "gold"),
}


def timetable(site):
    now = timezone.now()
    rows = []
    for kind, (label, note) in SCHEDULE.items():
        saved = ActivityReport.objects.filter(site=site, kind=kind).first()
        rows.append(
            {
                "kind": kind,
                "label": label,
                "note": note,
                "ready": saved and saved.end == latest(kind, now),
                "saved": saved,
                "next": due(upcoming(kind, now)),
            }
        )
    return rows


class Period(forms.Form):
    start = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    metric = forms.MultipleChoiceField(
        label="Metrics",
        choices=list(LABELS.items()),
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Select at least one metric."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate(timezone=EAT).isoformat()
        for name in ("start", "end"):
            self.fields[name].widget.attrs.update(min="1900-01-01", max=today)

    def clean_metric(self):
        selected = set(self.cleaned_data["metric"])
        return [key for key in LABELS if key in selected]

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        start, end = data["start"], data["end"]
        if not date(1900, 1, 1) <= start <= end <= timezone.localdate():
            raise forms.ValidationError(
                "Choose a valid range ending no later than today."
            )
        if (end - start).days >= 366:
            raise forms.ValidationError("Choose up to 366 days per download.")
        return data


def series(start, end, grouped):
    """Include empty days or months. Missing turnaround is distinct from zero."""
    monthly = (end - start).days > 62
    periods = {}
    for offset in range((end - start).days):
        day = start + timedelta(days=offset)
        period = day.replace(day=1) if monthly else day
        if period not in periods:
            periods[period] = period.strftime("%b %Y" if monthly else "%d %b %Y")
    return [
        (
            label,
            *[
                values.get(period, None if key == "hours" else 0)
                for key, values in grouped.items()
            ],
        )
        for period, label in periods.items()
    ]


def export(request, fmt, metrics, start, end, stamp, title, saved=None, trend=None):
    if fmt not in ("csv", "pdf"):
        raise Http404
    a = request.assignment
    name = f"lab-{start}-{end - DAY}.{fmt}"
    response = HttpResponse(
        content_type="text/csv; charset=utf-8" if fmt == "csv" else "application/pdf"
    )
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    stamp = stamp.astimezone(EAT).strftime("%Y-%m-%d %H:%M EAT")
    note = "DEMO ONLY" if getattr(settings, "DEMO_ONLY", False) else "INTERNAL"
    if fmt == "csv":
        writer = csv.writer(response)
        writer.writerow(
            [
                "Classification",
                "Site ID",
                "Report",
                "Start",
                "End",
                "Generated",
                "Measure",
                "Value",
            ]
        )
        for key in LABELS:
            if key not in metrics:
                continue
            label = LABELS[key]
            writer.writerow(
                [note, a.site_id, title, start, end - DAY, stamp, label, metrics[key]]
            )
        if trend:
            writer.writerow([])
            writer.writerow(["Period", *trend[0]])
            writer.writerows(trend[1])
    else:
        pdf = Canvas(response, pagesize=A4)
        pdf.setTitle("AFA laboratory activity")
        pdf.setFillColorRGB(0.05, 0.32, 0.23)
        pdf.setFont("Helvetica-Bold", 22)
        pdf.drawString(44, 785, "Laboratory activity")
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawRightString(550, 785, note)
        pdf.setFont("Helvetica", 11)
        pdf.drawString(44, 754, f"{a.site.name[:52]}   /   {title}")
        pdf.drawString(44, 731, f"{start} to {end - DAY}   /   Generated {stamp}")
        y = 685
        for key in LABELS:
            if key not in metrics:
                continue
            label = LABELS[key]
            pdf.drawString(44, y, label)
            pdf.drawRightString(
                550,
                y,
                str(metrics[key])
                if metrics[key] is not None
                else "No eligible records",
            )
            pdf.setStrokeColorRGB(0.86, 0.9, 0.88)
            pdf.line(44, y - 9, 550, y - 9)
            y -= 30
        pdf.setFont("Helvetica", 10)
        for line in (
            "Counts use the date of each event in Nairobi. Issues include amendments.",
            "Turnaround runs from receipt to first issue, for first issues in this period.",
            "Internal workload summary only. No test results or conformity decisions.",
            "Keep within approved AFA storage and retention controls.",
        ):
            pdf.drawString(44, y, line)
            y -= 18
        pdf.save()
    record(
        a,
        saved or a,
        "Activity summary downloaded",
        format=fmt,
        start=str(start),
        end=str(end - DAY),
        report=title,
        metrics=list(metrics),
    )
    return response


@restricted(*READERS)
@require_safe
def insights(request):
    a = request.assignment
    today = timezone.localdate()
    query = request.GET
    selected = (
        query.getlist("metric")
        if "metric" in query or "apply" in query
        else list(LABELS)
    )
    form = Period(
        {
            "start": query.get("start", today.replace(day=1)),
            "end": query.get("end", today),
            "metric": selected,
        }
    )
    data = {"period": form, "today": today, "manager": a.role == R.MANAGER}
    if form.is_valid():
        params = form.cleaned_data
        start, end, keys = params["start"], params["end"] + DAY, params["metric"]
        numbers, grouped = calculate(a.site, start, end, keys)
        points = series(start, end, grouped)
        now = timezone.now()
        if "format" in query:
            return export(
                request,
                query["format"],
                numbers,
                start,
                end,
                now,
                "Custom period",
                trend=([LABELS[key] for key in keys], points),
            )
        record(
            a,
            a,
            "Activity dashboard viewed",
            start=str(start),
            end=str(end - DAY),
            metrics=keys,
        )
        charts = []
        for index, key in enumerate(keys, 1):
            peak = max(
                (row[index] for row in points if row[index] is not None), default=0
            )
            if peak or (key == "hours" and numbers[key] is not None):
                charts.append(
                    {
                        "name": LABELS[key],
                        "peak": peak or 1,
                        "points": [(row[0], row[index]) for row in points],
                    }
                )
        highlights = keys if len(keys) <= 4 else [k for k in HIGHLIGHTS if k in keys]
        data.update(
            stamp=now,
            start=start,
            end=end - DAY,
            charts=charts,
            filters=urlencode(
                {"start": start, "end": end - DAY, "metric": keys}, doseq=True
            ),
            cards=[
                (
                    LABELS[k],
                    numbers[k],
                    *HIGHLIGHTS.get(k, ("chart-no-axes-combined", "blue")),
                )
                for k in highlights
            ],
            measures=[(LABELS[k], numbers[k]) for k in keys],
        )
    return render(
        request, "insights.html", data, status=200 if form.is_valid() else 400
    )


@restricted(*READERS)
@require_safe
def archive(request):
    a = request.assignment
    qs = ActivityReport.objects.filter(site=a.site)
    kind = request.GET.get("kind", "")
    if kind:
        if kind not in SCHEDULE:
            raise Http404
        qs = qs.filter(kind=kind)
    if "report" in request.GET:
        key = forms.IntegerField(min_value=1, max_value=2**63 - 1)
        try:
            pk = key.clean(request.GET["report"])
        except forms.ValidationError as error:
            raise Http404 from error
        report = get_object_or_404(qs, pk=pk)
        fmt = request.GET.get("format", "view")
        if fmt == "view":
            sections = {
                "Sampling and reception": [],
                "Laboratory work and reporting": [],
            }
            for key, label in LABELS.items():
                if key not in report.metrics:
                    continue
                if key in {
                    "requests",
                    "received",
                    "accepted",
                    "qualified",
                    "rejected",
                    "holds",
                }:
                    section = "Sampling and reception"
                else:
                    section = "Laboratory work and reporting"
                sections[section].append((label, report.metrics[key]))
            record(a, report, "Scheduled report viewed", kind=report.kind)
            return render(
                request,
                "activity_report.html",
                {
                    "report": report,
                    "label": SCHEDULE[report.kind][0],
                    "through": report.end - DAY,
                    "sections": sections.items(),
                    "kind": kind,
                    "page": request.GET.get("page", "1"),
                },
            )
        return export(
            request,
            fmt,
            report.metrics,
            report.start,
            report.end,
            report.generated,
            SCHEDULE[report.kind][0],
            saved=report,
        )
    page = Paginator(qs, 18).get_page(request.GET.get("page"))
    for report in page:
        report.label = SCHEDULE[report.kind][0]
        report.through = report.end - DAY
    record(a, a, "Scheduled reports viewed", kind=kind)
    return render(
        request,
        "archive.html",
        {"returns": page, "schedule": timetable(a.site), "kind": kind},
    )


@restricted(R.ICT)
def controls(request):
    a = request.assignment
    demo = getattr(settings, "DEMO_ONLY", False)
    grants = Assignment.objects.filter(
        site=a.site, revoked=False, ends__gt=timezone.now(), user__is_active=True
    ).exclude(role=R.CLIENT)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "retry":
            count = generate(a.site_id)
            record(a, a, "Report pipeline checked", generated=count)
            messages.success(
                request, f"Pipeline checked. Created {count} missing reports."
            )
        elif action == "revoke" and not demo:
            ref = request.POST.get("authority", "").strip()
            pk = request.POST.get("grant", "")
            if not ref or len(ref) > 160 or not pk.isdecimal() or len(pk) > 18:
                raise PermissionDenied
            target = get_object_or_404(
                grants.select_for_update().exclude(user=a.user).exclude(role=R.ICT),
                pk=pk,
            )
            target.revoked = True
            target.save(update_fields=["revoked"])
            record(a, target, "Site assignment revoked", ref)
            messages.success(
                request, "Assignment revoked. Other assignments are unchanged."
            )
        else:
            raise PermissionDenied
        return redirect("controls")
    record(a, a, "ICT controls viewed")
    return render(
        request,
        "controls.html",
        {
            "grants": grants.select_related("user").order_by("user__email", "role"),
            "schedule": timetable(a.site),
        },
    )
