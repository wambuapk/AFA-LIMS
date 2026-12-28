"""Editable, unsigned entries separated from issued records and demo identities."""

from uuid import UUID, uuid4

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Max
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_safe

from science.registers import RegisterDraft
from staff.access import R, restricted
from staff.models import record

from .form_library import REGISTER_FORMS, TITLES, WorkingCopy
from .offline import XLSX, bundle, workbook

READERS = (R.ANALYST, R.SUPERVISOR, R.QUALITY)
ROLE_STEPS = {
    R.OFFICER: ("work-sampling", "F-03"),
    R.RECEPTION: ("samples", "F-02", "F-03", "work-receipt"),
    R.REVIEW: ("work-review", "F-19"),
    R.SIGN: ("work-publish", "F-19"),
}


def allowed(a, key):
    if key not in TITLES:
        raise Http404
    if a.role not in READERS and key not in ROLE_STEPS.get(a.role, ()):
        raise PermissionDenied


def demo():
    return getattr(settings, "DEMO_ONLY", False)


def namespace(a):
    return f"forms_{a.site_id}_{a.pk}"


def rows(request, key=None, series=None):
    a = request.assignment
    if demo():
        return [
            row
            for row in reversed(request.session.get(namespace(a), []))
            if (not key or row["template"] == key)
            and (not series or row["series"] == series)
        ]
    qs = RegisterDraft.objects.filter(owner=a, site=a.site)
    if key:
        qs = qs.filter(template=key)
    if series:
        qs = qs.filter(series=series)
    else:
        qs = qs.filter(
            pk__in=qs.order_by()
            .values("series")
            .annotate(last=Max("pk"))
            .values("last")
        )
    return list(qs.values("template", "series", "values", "version", "saved", "reason"))


def summaries(request, key=None):
    latest = {}
    for row in rows(request, key):
        if row["template"] in TITLES and row["series"] not in latest:
            row["title"] = TITLES.get(row["template"], row["template"])
            row["summary"] = " · ".join(
                v[:70] for v in list(row["values"].values())[:3]
            )
            latest[row["series"]] = row
    return list(latest.values())


def history(request, key):
    allowed(request.assignment, key)
    if "edit" not in request.GET:
        return []
    try:
        series = str(UUID(request.GET["edit"]))
    except ValueError:
        raise Http404 from None
    entries = rows(request, key, series)
    if not entries:
        raise Http404
    return entries


def save(request, key, form, previous, reason):
    a = request.assignment
    item = {
        "series": str(previous["series"]) if previous else str(uuid4()),
        "template": key,
        "values": form.values_for_storage(),
        "version": previous["version"] + 1 if previous else 1,
        "reason": reason,
    }
    if demo():
        log = request.session.get(namespace(a), [])
        if len(log) >= 100:
            form.add_error(
                None, "Session limit reached. Download your drafts before signing out."
            )
            return None
        request.session[namespace(a)] = [
            *log,
            {**item, "saved": timezone.localtime().strftime("%d %b %Y, %H:%M EAT")},
        ]
    else:
        draft = RegisterDraft.objects.create(site=a.site, owner=a, **item)
        record(
            a,
            draft,
            "Working copy revised" if previous else "Working copy created",
            reason,
            template=key,
            version=item["version"],
            series=item["series"],
        )
    return item["series"]


@sensitive_post_parameters()
@restricted(*READERS, *ROLE_STEPS)
def editor(request, key):
    a = request.assignment
    entries = history(request, key)
    previous = entries[0] if entries else {}
    values = previous.get("values", {})
    form = WorkingCopy(
        key, request.POST if request.method == "POST" else None, initial=values
    )
    reason = request.POST.get("change_note", "").strip()
    if request.method == "POST":
        if request.POST.get("draft_version") != str(
            previous.get("version", 0)
        ) or request.POST.get("series", "") != str(previous.get("series", "")):
            return render(request, "draft_conflict.html", {"key": key}, status=409)
        if form.is_valid():
            if previous and not reason:
                form.add_error(None, "Give the reason for this revision.")
            elif len(reason) > 240:
                form.add_error(None, "Keep the change reason within 240 characters.")
            elif values == form.values_for_storage():
                form.add_error(None, "No changes to save.")
            else:
                series = save(request, key, form, previous, reason)
                if series:
                    messages.success(
                        request,
                        "Draft saved. You can continue editing or download a copy.",
                    )
                    return redirect(
                        reverse("draft_editor", args=[key]) + "?edit=" + series
                    )
    if previous and not demo():
        record(
            a, a, "Working copy viewed", template=key, series=str(previous["series"])
        )
    for entry in entries:
        entry["fields"] = [
            (
                field.label,
                dict(field.choices).get(value, value)
                if hasattr(field, "choices")
                else value,
            )
            for name, field in form.fields.items()
            if (value := entry["values"].get(name))
        ]
    return render(
        request,
        "draft_editor.html",
        {
            "key": key,
            "title": TITLES[key],
            "form": form,
            "draft": previous,
            "entries": entries,
            "reason": reason,
            "drafts": summaries(request, key),
            "can_post": a.role == R.QUALITY and key in REGISTER_FORMS and not demo(),
            "is_step": key.startswith("work-"),
            "is_register": key in {*REGISTER_FORMS, "documents"}
            and (key != "references" or a.role == R.QUALITY),
            "library": a.role in READERS,
        },
    )


@restricted(*READERS, *ROLE_STEPS)
@require_safe
def download(request, key):
    a = request.assignment
    if key == "all":
        if a.role not in READERS:
            raise PermissionDenied
        content, kind, filename = (
            bundle(a.site.name),
            "application/zip",
            "laboratory-forms.zip",
        )
        entries = []
    else:
        entries = history(request, key)
        content = workbook(key, a.site.name, entries[0]["values"] if entries else None)
        suffix = f"-draft-v{entries[0]['version']}" if entries else "-blank"
        kind, filename = XLSX, f"{key}{suffix}.xlsx"
    record(
        a,
        a,
        "Working copy downloaded",
        template=key,
        series=str(entries[0]["series"]) if entries else "",
        version=entries[0]["version"] if entries else 0,
    )
    return HttpResponse(
        content,
        content_type=kind,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
