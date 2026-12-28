import csv
import hashlib
import io
import re
from datetime import date

from django import forms
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from intake.views import data
from staff.access import R, restricted
from staff.models import record

from .models import Batch, Mapping, Publication

COLUMNS = "eac kenya commodity form scheme valid_from valid_until verification".split()


def validate(raw):
    rows = []
    errors = []
    seen = set()
    total = 0
    try:
        reader = csv.reader(
            io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
        if next(reader, None) != COLUMNS:
            return [], ["Missing or incorrect column headings."], 0
        for line, values in enumerate(reader, 2):
            total += 1
            try:
                if len(values) != len(COLUMNS):
                    raise ValueError("wrong column count")
                item = dict(zip(COLUMNS, values))
                if not re.fullmatch("[0-9]{8}", item["eac"]) or not re.fullmatch(
                    "[0-9]{10}", item["kenya"]
                ):
                    raise ValueError("expected 8 and 10 ASCII digits")
                for key, value in item.items():
                    if (
                        (not value and key != "valid_until")
                        or value != value.strip()
                        or "\0" in value
                        or len(value) > (80 if key == "scheme" else 160)
                    ):
                        raise ValueError("invalid " + key)
                try:
                    start = date.fromisoformat(item["valid_from"])
                    end = (
                        date.fromisoformat(item["valid_until"])
                        if item["valid_until"]
                        else None
                    )
                    if end and end < start:
                        raise ValueError
                except ValueError:
                    raise ValueError("invalid validity interval") from None
                key = tuple(values[:6])
                if key in seen:
                    raise ValueError("duplicate mapping")
                seen.add(key)
                rows.append(item)
            except ValueError as err:
                errors.append(f"Row {line} — {err}")
    except (UnicodeDecodeError, csv.Error):
        errors.append("Unreadable UTF-8 CSV.")
    if not total:
        errors.append("No mappings supplied.")
    return [] if errors else rows, errors, total


class Upload(forms.Form):
    source = forms.CharField(max_length=240)
    version = forms.CharField(max_length=80)
    master = forms.FileField(label="Authorised UTF-8 CSV")

    def clean_master(self):
        f = self.cleaned_data["master"]
        if f.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Maximum 5 MiB.")
        return f


@restricted(R.QUALITY)
def imports(request):
    a = request.assignment
    form = Upload(data(request), request.FILES or None)
    if form.is_valid():
        raw = form.cleaned_data["master"].read()
        digest = hashlib.sha256(raw).hexdigest()
        if Batch.objects.filter(digest=digest).exists():
            form.add_error("master", "Already staged. Consult the catalogue owner.")
        else:
            rows, errors, total = validate(raw)
            b = Batch.objects.create(
                officer=a,
                digest=digest,
                total=total,
                errors=errors,
                source=form.cleaned_data["source"],
                version=form.cleaned_data["version"],
            )
            Mapping.objects.bulk_create([Mapping(batch=b, **row) for row in rows])
            record(a, b, "Master staged", sha256=digest)
            return redirect("batch", b.pk)
    record(a, a, "Catalogue viewed")
    return render(
        request,
        "imports.html",
        dict(
            form=form,
            batches=Batch.objects.filter(officer__site=a.site).order_by("-at"),
            columns=", ".join(COLUMNS),
        ),
    )


@restricted(R.QUALITY)
def batch(request, pk):
    a = request.assignment
    b = get_object_or_404(Batch, pk=pk, officer__site=a.site)
    record(a, b, "Reconciliation viewed")
    return render(
        request,
        "batch.html",
        {"b": b, "can_publish": a.catalogue_owner and b.officer.user_id != a.user_id},
    )


@require_POST
@restricted(R.QUALITY)
def publish(request, pk):
    a = request.assignment
    b = get_object_or_404(
        Batch.objects.select_for_update(), pk=pk, officer__site=a.site
    )
    reason = request.POST.get("reason", "").strip()
    if (
        not a.catalogue_owner
        or a.user_id == b.officer.user_id
        or b.errors
        or not b.total
        or b.rows.count() != b.total
        or hasattr(b, "publication")
        or not 0 < len(reason) <= 240
    ):
        raise PermissionDenied
    Publication.objects.create(batch=b, owner=a, reason=reason)
    record(a, b, "Catalogue published internally", reason)
    return redirect("batch", b.pk)
