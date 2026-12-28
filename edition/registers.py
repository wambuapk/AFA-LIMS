"""Read-only laboratory catalogue for staff, with Quality-controlled entries."""

from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import F, Max, Q, Sum
from django.forms.models import model_to_dict
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_safe

from science.models import EquipmentEntry, Movement, Resource, StockLot
from science.registers import RegisterReference, deadline
from science.views import assigned
from staff.access import R, restricted
from staff.models import record

from . import drafts
from .form_library import ALIASES, TITLES
from .register_forms import (
    EquipmentForm,
    EquipmentLogForm,
    LotForm,
    MovementForm,
    ReferenceForm,
)
from .register_sources import REFERENCE_TYPES, SOURCES, source_key
from .standards import FORM_MAP

READERS = (R.ANALYST, R.SUPERVISOR, R.QUALITY)
REGISTERS = {
    "equipment": (
        "Equipment",
        "ruler",
        "Equipment IDs, locations and calibration and maintenance deadlines.",
    ),
    "calibration": (
        "Calibration & service",
        "calendar-check",
        "Calibration certificates, checks, maintenance, repairs and faults.",
    ),
    "stock": (
        "Reagents & stock",
        "boxes",
        "Reagents, standards and consumables by item, supplier and lot.",
    ),
    "movements": (
        "Stock movements",
        "history",
        "Receipts, opening, issues, adjustments and disposal by lot.",
    ),
    "documents": (
        "Methods & SOPs",
        "library-big",
        "Controlled documents and method revisions for your laboratory.",
    ),
}
FORMS = {
    "references": (
        ReferenceForm,
        "Catalogue a record",
        "Enter approved record IDs and filing references only. Do not include personal details, readings or document contents. Add a new revision for corrections.",
    ),
    "equipment": (
        EquipmentForm,
        "Register equipment",
        "New equipment awaits separate release. Record calibration evidence in Calibration & service.",
    ),
    "calibration": (
        EquipmentLogForm,
        "Log equipment event",
        "Select a registered instrument. Faults, malfunction reports and unresolved outcomes quarantine the resource and flag linked work. A satisfactory entry cannot release equipment.",
    ),
    "stock": (
        LotForm,
        "Register stock lot",
        "Create one record per item and lot. Post the received quantity separately in Stock movements. Registration does not release a lot.",
    ),
    "movements": (
        MovementForm,
        "Record movement",
        "All quantities use the unit recorded on the lot. Corrections require a new, referenced adjustment.",
    ),
}


def links(role):
    entries = []
    if role in (R.ANALYST, R.SUPERVISOR):
        entries.append(
            ("samples" if role == R.ANALYST else "received", "Samples", "test-tubes")
        )
    entries.append(("disposal", "Sample disposal", "trash-2"))
    entries.extend((key, name, icon) for key, (name, icon, _) in REGISTERS.items())
    if role == R.QUALITY:
        entries.append(("references", "Record index", "archive"))
    entries.append(("register_guide", "Register guide", "book-open"))
    return [(key, label, icon, reverse(key)) for key, label, icon in entries]


@restricted(R.ANALYST)
@require_safe
def samples(request):
    a = request.assignment
    q = request.GET.get("q", "").strip()[:100]
    work = assigned(a).select_related("receipt__sample__case", "run__method", "result")
    if q:
        work = work.filter(
            Q(receipt__lab_id__icontains=q)
            | Q(receipt__sample__commodity__icontains=q)
            | Q(run__method__code__icontains=q)
        )
    page = Paginator(work.order_by("receipt__sample__case__due", "pk"), 20).get_page(
        request.GET.get("page")
    )
    record(a, a, "Assigned samples viewed", rows=[w.pk for w in page])
    return render(request, "assigned_samples.html", {"q": q, "page": page})


def register_rows(a, key, q, category, resource):
    resources = Resource.objects.filter(site=a.site)
    if resource:
        resources = resources.filter(pk=resource)
    search = Q(code__icontains=q) | Q(version__icontains=q)
    if key == "equipment":
        return (
            resources.filter(kind="instrument")
            .filter(
                search
                | Q(equipment__serial__icontains=q)
                | Q(equipment__name__icontains=q)
                | Q(equipment__location__icontains=q)
                | Q(equipment__brand__icontains=q)
            )
            .select_related("equipment")
            .prefetch_related("equipment__entries")
            .order_by("code", "-valid_from")
        )
    if key == "stock":
        rows = (
            resources.filter(kind="lot")
            .filter(
                search
                | Q(stock__name__icontains=q)
                | Q(stock__supplier__icontains=q)
                | Q(stock__location__icontains=q)
            )
            .select_related("stock")
            .annotate(
                balance=Sum("stock__movements__change", default=0),
                opened=Max(
                    "stock__movements__date", filter=Q(stock__movements__kind="open")
                ),
            )
        )
        if category == "low":
            rows = rows.filter(balance__lte=F("stock__reorder"))
        elif category == "expiry":
            rows = rows.filter(until__lte=timezone.now() + timedelta(days=30))
        elif category:
            rows = rows.filter(stock__category=category)
        return rows.order_by("until", "pk")
    if key == "calibration":
        rows = (
            EquipmentEntry.objects.filter(
                equipment__resource__in=resources.filter(kind="instrument")
            )
            .filter(
                Q(equipment__resource__code__icontains=q)
                | Q(equipment__name__icontains=q)
                | Q(reference__icontains=q)
                | Q(workstation__icontains=q)
            )
            .select_related("equipment__resource")
        )
    elif key == "movements":
        rows = (
            Movement.objects.filter(lot__resource__in=resources.filter(kind="lot"))
            .filter(
                Q(lot__resource__code__icontains=q)
                | Q(lot__resource__version__icontains=q)
                | Q(lot__name__icontains=q)
                | Q(reference__icontains=q)
            )
            .select_related("lot__resource")
        )
    else:
        rows = (
            resources.filter(kind__in=("document", "method"))
            .filter(search)
            .order_by("code", "-valid_from")
        )
    return rows.filter(kind=category) if category else rows


OPTIONS = {
    "stock": [
        *StockLot._meta.get_field("category").choices,
        ("low", "Low stock"),
        ("expiry", "Expired or due in 30 days"),
    ],
    "calibration": EquipmentEntry._meta.get_field("kind").choices,
    "movements": Movement._meta.get_field("kind").choices,
    "documents": [("document", "Documents"), ("method", "Methods")],
}


@restricted(*READERS)
@require_safe
def register(request, key):
    a = request.assignment
    title, icon, note = REGISTERS[key]
    q = request.GET.get("q", "").strip()[:100]
    category = request.GET.get("category", "")
    resource = request.GET.get("resource", "")
    if category and category not in dict(OPTIONS.get(key, ())):
        raise Http404
    if resource and (len(resource) > 18 or not resource.isdecimal()):
        raise Http404
    rows = register_rows(a, key, q, category, resource)
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    now = timezone.now()
    for row in page:
        if isinstance(row, Resource):
            row.validity = (
                "Expired"
                if row.until <= now
                else "Not yet effective"
                if row.valid_from > now
                else deadline(timezone.localdate(row.until))
            )
        if key == "equipment" and hasattr(row, "equipment"):
            row.last, row.cal_due, row.service_due = row.equipment.schedule
            row.cal_state = deadline(row.cal_due)
            row.service_state = deadline(row.service_due)
    record(a, a, "Register viewed", register=key, rows=[r.pk for r in page])
    add = (
        FORMS[key][1]
        if key in FORMS
        and (a.role == R.QUALITY or getattr(settings, "DEMO_ONLY", False))
        else None
    )
    return render(
        request,
        "lab_register.html",
        {
            "key": key,
            "title": title,
            "icon": icon,
            "note": note,
            "q": q,
            "category": category,
            "options": OPTIONS.get(key),
            "page": page,
            "add": add,
            "resource": resource,
            "drafts": drafts.summaries(request, key),
        },
    )


def correction(a, key, pk):
    if not pk.isdecimal() or len(pk) > 18:
        raise Http404
    if key in ("equipment", "stock"):
        resource = get_object_or_404(
            Resource, site=a.site, pk=pk, kind=FORMS[key][0].kind
        )
        if not hasattr(resource, key):
            raise Http404
        original = getattr(resource, key)
        initial = model_to_dict(original)
        initial.update(
            code=resource.code,
            valid_from=resource.valid_from,
            until=resource.until,
            evidence=resource.evidence,
        )
        locked = ("code",)
        note = "Enter a new register revision. The original resource and its history stay intact. The new resource requires separate release."
        if key == "stock":
            note = "Use a separately authorised replacement lot reference. This creates an unverified profile with no balance. Use Stock movements for quantity adjustments."
    elif key == "calibration":
        original = get_object_or_404(
            EquipmentEntry, pk=pk, equipment__resource__site=a.site
        )
        initial = model_to_dict(original)
        initial.pop("reference")
        initial["malfunction"] = "yes" if original.malfunction else "no"
        locked = ("equipment",)
        note = "Enter the new service or correction reference. The original record and any active holds remain in place."
    elif key == "movements":
        original = get_object_or_404(Movement, pk=pk, lot__resource__site=a.site)
        initial = {"lot": original.lot_id}
        locked = ("lot",)
        note = f"Original movement {original.reference} changed stock by {original.change} {original.lot.unit}. Enter only the adjustment and a new transaction reference."
    else:
        original = get_object_or_404(RegisterReference, pk=pk, site=a.site)
        initial = model_to_dict(original)
        initial.pop("version")
        locked = ("source", "reference")
        note = (
            "Enter a new revision. The previous filing reference remains in the index."
        )
    return original, initial, locked, note


@restricted(*READERS)
def entry(request, key):
    a = request.assignment
    demo = getattr(settings, "DEMO_ONLY", False)
    if demo and request.method == "GET":
        return redirect("draft_editor", key=key)
    if demo or a.role != R.QUALITY:
        raise PermissionDenied
    form_class, title, note = FORMS[key]
    extra = {}
    original = None
    if len({"resource", "edit", "correct"}.intersection(request.GET)) > 1:
        raise Http404
    if "correct" in request.GET:
        original, extra["initial"], locked, note = correction(
            a, key, request.GET["correct"]
        )
        title = "Correct record"
    if "resource" in request.GET:
        resource = request.GET["resource"]
        if (
            key not in ("equipment", "stock")
            or len(resource) > 18
            or not resource.isdecimal()
        ):
            raise Http404
        qs = Resource.objects.filter(site=a.site, kind=form_class.kind)
        if request.method == "POST":
            qs = qs.select_for_update()
        existing = get_object_or_404(qs, pk=resource)
        if hasattr(existing, key):
            raise Http404
        extra["existing"] = existing
        title = "Complete resource profile"
        note = (
            "The existing resource code, validity and release status will be preserved."
        )
    if "edit" in request.GET:
        latest = drafts.history(request, key)[0]
        if request.method == "POST" and request.POST.get("draft_version") != str(
            latest["version"]
        ):
            return render(request, "draft_conflict.html", {"key": key}, status=409)
        extra["initial"] = {
            k: v
            for k, v in latest["values"].items()
            if k in form_class.base_fields and k not in ("equipment", "lot")
        }
        note = "Review the saved draft. Confirm any linked equipment or lot in the official register before posting."
    else:
        latest = None
    form = form_class(a, request.POST if request.method == "POST" else None, **extra)
    if original:
        for field in locked:
            form.fields[field].disabled = True
        if key == "movements":
            form.fields["kind"].choices = [
                (k, v)
                for k, v in form.fields["kind"].choices
                if k in ("", "increase", "decrease")
            ]
        form.fields["change_note"] = forms.CharField(
            label="Reason for correction", max_length=240
        )
    if form.is_valid():
        try:
            with transaction.atomic():
                obj = form.store()
                if original:
                    record(
                        a,
                        obj,
                        "Register correction",
                        form.cleaned_data["change_note"],
                        previous=original.pk,
                        register=key,
                    )
                if latest:
                    record(
                        a,
                        obj,
                        "Posted from working copy",
                        series=str(latest["series"]),
                        version=latest["version"],
                    )
        except IntegrityError:
            form.add_error(
                None,
                "Check for a duplicate reference or an invalid entry. Nothing was saved.",
            )
        else:
            messages.success(request, f"Record {obj.pk} saved.")
            return redirect(key)
    return render(
        request,
        "register_entry.html",
        {
            "section": key,
            "key": key,
            "title": title,
            "note": note,
            "form": form,
            "draft": latest,
            "original": original,
        },
    )


@restricted(*READERS)
@require_safe
def guide(request):
    role = request.assignment.role
    destinations = {key: reverse(key) for key in REGISTERS}
    if role == R.ANALYST:
        destinations["runs"] = reverse("runs")
    if role == R.SUPERVISOR:
        destinations["samples"] = reverse("received")
    if role == R.QUALITY:
        destinations["resources"] = reverse("resources")
    rows = [
        (
            code,
            title,
            state,
            destinations.get(key),
            ALIASES.get(source_key(code, key), code),
            FORM_MAP[ALIASES.get(source_key(code, key), code)],
        )
        for code, title, state, key in SOURCES
    ]
    return render(
        request,
        "register_guide.html",
        {
            "rows": rows,
            "drafts": drafts.summaries(request),
            "additional": [
                (key, label)
                for key, label in TITLES.items()
                if key.startswith("work-")
                or key in ("stock", "movements", "references")
            ],
        },
    )


@restricted(R.QUALITY)
@require_safe
def references(request):
    a = request.assignment
    q = request.GET.get("q", "").strip()[:100]
    category = request.GET.get("category", "")
    types = dict(REFERENCE_TYPES)
    if category and category not in types:
        raise Http404
    records = RegisterReference.objects.filter(site=a.site).filter(
        Q(reference__icontains=q) | Q(location__icontains=q)
    )
    if category:
        records = records.filter(source=category)
    page = Paginator(records, 20).get_page(request.GET.get("page"))
    for row in page:
        row.title = types.get(row.source, row.source)
        row.state = deadline(row.review_due)
    record(a, a, "Controlled record index viewed", rows=[r.pk for r in page])
    return render(
        request,
        "reference_list.html",
        {"page": page, "q": q, "options": REFERENCE_TYPES, "category": category},
    )
