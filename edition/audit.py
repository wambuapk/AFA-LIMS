"""Read-only audit views. Session exercises are never mixed with staff records."""

from datetime import datetime

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from science import integrity
from science.models import Result
from staff.access import R, restricted
from staff.models import Event, record

from . import drafts

OVERSIGHT = (R.QUALITY, R.SUPERVISOR)
SECURITY = (*OVERSIGHT, R.ICT, R.MANAGER)
STAFF = tuple(role for role in R if role not in (R.CLIENT, R.AUDIT))
TABS = {
    "activity": "Activity",
    "results": "Result history",
    "alerts": "Integrity alerts",
}


class Filters(forms.Form):
    q = forms.CharField(required=False, max_length=100, label="Search")
    start = forms.DateField(
        required=False, label="From", widget=forms.DateInput(attrs={"type": "date"})
    )
    end = forms.DateField(
        required=False, label="To", widget=forms.DateInput(attrs={"type": "date"})
    )

    def clean(self):
        data = super().clean()
        today = timezone.localdate()
        for key in ("start", "end"):
            if data.get(key) and data[key] > today:
                self.add_error(key, "Select today or an earlier date.")
        if data.get("start") and data.get("end") and data["start"] > data["end"]:
            self.add_error("end", "Choose an end date on or after the start date.")
        return data


def events(a):
    site = Event.objects.filter(site=a.site)
    scope = Q(assignment=a)
    if a.role in OVERSIGHT:
        scope |= Q(target__startswith="science.") | Q(target__startswith="intake.")
    if a.role in SECURITY:
        scope |= Q(action__in=integrity.ALERTS)
    return site.filter(scope).order_by("-at", "-pk")


def results(a):
    if a.role not in OVERSIGHT:
        raise PermissionDenied
    return Result.objects.filter(
        work__run__site=a.site,
        work__receipt__sample__case__policy__site=a.site,
        author__site=a.site,
    )


def changes(before, current):
    if before is None:
        return []
    return [
        (key, before.get(key), current.get(key))
        for key in dict.fromkeys([*before, *current])
        if before.get(key) != current.get(key)
    ]


def comparison(previous, result):
    def fields(item):
        return {title: getattr(item, name) for name, title in integrity.FIELDS.items()}

    return changes(fields(previous) if previous else None, fields(result))


def staff_rows(a, tab, filters):
    q = filters["q"]
    if tab == "results":
        rows = (
            results(a)
            .select_related("work__receipt__sample", "author__user")
            .order_by("-submitted", "-pk")
        )
        date = "submitted"
        if q:
            rows = rows.filter(
                Q(work__receipt__lab_id__icontains=q)
                | Q(work__receipt__sample__identifier__icontains=q)
                | Q(work__receipt__sample__service__icontains=q)
            )
    else:
        rows = events(a).select_related("actor")
        date = "at"
        if tab == "alerts":
            rows = rows.filter(action__in=integrity.ALERTS)
        if q:
            search = Q(action__icontains=q)
            if a.role != R.MANAGER:
                search |= Q(actor__username__icontains=q)
            if a.role not in (R.ICT, R.MANAGER):
                search |= Q(target__icontains=q)
            if q.lstrip("#").isascii() and q.lstrip("#").isdigit() and len(q) < 19:
                event = Q(pk=int(q.lstrip("#")))
                search = event if q.startswith("#") else search | event
            rows = rows.filter(search)
    for name, lookup in (("start", "gte"), ("end", "lte")):
        if filters.get(name):
            rows = rows.filter(**{f"{date}__date__{lookup}": filters[name]})
    return rows


def practice_rows(request, tab, filters):
    a = request.assignment
    items = list(request.session.get(f"audit_{a.pk}", []))
    for key, case in request.session.get(f"practice_{a.pk}", {}).items():
        previous = None
        entries = []
        for entry in case["log"]:
            is_result = entry["title"] == "Record result"
            fields = dict(entry["fields"])
            entries.append(
                {
                    "at": entry["at"],
                    "action": entry["title"],
                    "role": entry["role"],
                    "target": " · ".join(
                        filter(
                            None,
                            [
                                case.get("lab_id"),
                                case.get("sampling", {}).get("identifier"),
                                case.get("sampling", {}).get("service"),
                            ],
                        )
                    ),
                    "result": is_result
                    or entry["title"]
                    in ("Technical review", "Publish result", "Assign test"),
                    "changes": changes(previous, fields) if is_result else [],
                    "url": reverse("lab_work") + "?case=" + key,
                }
            )
            if is_result:
                previous = fields
        items.extend(reversed(entries))
    for item in drafts.rows(request):
        items.append(
            {
                "at": item["saved"],
                "action": f"Working copy · Revision {item['version']}",
                "target": drafts.TITLES[item["template"]],
                "reason": item["reason"],
                "url": reverse("draft_editor", args=[item["template"]])
                + "?edit="
                + item["series"],
            }
        )
    visible = []
    for item in items:
        at = datetime.strptime(item["at"], "%d %b %Y, %H:%M EAT")
        if (tab == "alerts" and not item.get("alert")) or (
            tab == "results" and not item.get("result")
        ):
            continue
        if (
            filters["start"]
            and at.date() < filters["start"]
            or filters["end"]
            and at.date() > filters["end"]
        ):
            continue
        if (
            filters["q"].casefold()
            in f"{item['action']} {item.get('target', '')}".casefold()
        ):
            visible.append((at, item))
    return [row for _, row in sorted(visible, key=lambda pair: pair[0], reverse=True)]


@restricted(*STAFF)
@require_safe
def trail(request):
    a = request.assignment
    demo = getattr(settings, "DEMO_ONLY", False)
    tabs = TABS.copy()
    if a.role not in OVERSIGHT and not (demo and a.role == R.ANALYST):
        del tabs["results"]
    tab = request.GET.get("tab", "activity")
    if tab not in tabs:
        raise PermissionDenied
    form = Filters(request.GET)
    for key in ("start", "end"):
        form.fields[key].widget.attrs["max"] = timezone.localdate().isoformat()
    form.fields["q"].widget.attrs["placeholder"] = (
        "Lab ID, sample or test"
        if tab == "results"
        else "Action or record"
        if demo
        else "Action or event number"
        if a.role == R.MANAGER
        else "Action, event number or account"
    )
    rows = []
    if form.is_valid():
        rows = (
            practice_rows(request, tab, form.cleaned_data)
            if demo
            else staff_rows(a, tab, form.cleaned_data)
        )
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    if not demo and tab != "results":
        for event in page:
            event.role_label = dict(R.choices).get(event.role, event.role)
        if a.role in OVERSIGHT:
            attach_links(a, page)
    if not demo:
        record(a, a, "Audit trail viewed", section=tab)
    return render(
        request,
        "audit_trail.html",
        {
            "tabs": tabs,
            "tab": tab,
            "form": form,
            "page": page,
            "alerts": integrity.ALERTS,
            "oversight": a.role in OVERSIGHT,
            "redacted": a.role in (R.MANAGER, R.ICT),
        },
    )


@restricted(*OVERSIGHT)
@require_safe
def versions(request, pk):
    if getattr(settings, "DEMO_ONLY", False):
        raise PermissionDenied
    a = request.assignment
    history = list(
        results(a)
        .filter(work__receipt__lab_id=pk)
        .select_related(
            "work__receipt__sample",
            "author__user",
            "review__reviewer__user",
            "certificate__signer__user",
            "certificate__withdrawal",
        )
        .defer("certificate__pdf")
        .order_by("submitted", "pk")
    )
    if not history:
        raise Http404
    previous = None
    for index, item in enumerate(history, 1):
        integrity.verify_record(item)
        item.number = index
        item.changes = comparison(previous, item)
        previous = item
    record(a, history[0].work.receipt, "Result history viewed")
    return render(
        request,
        "result_history.html",
        {
            "history": reversed(history),
            "receipt": history[0].work.receipt,
        },
    )


@restricted(*OVERSIGHT)
@require_POST
def verify(request, pk):
    if getattr(settings, "DEMO_ONLY", False):
        raise PermissionDenied
    a = request.assignment
    item = get_object_or_404(results(a), pk=pk)
    sealed = integrity.verify_result(item)
    if hasattr(item, "certificate"):
        integrity.verify_certificate(item.certificate)
    record(
        a,
        item,
        "Integrity checked",
        fields_checked=sealed,
        certificate_checked=hasattr(item, "certificate"),
    )
    note = f"Result #{item.pk} · Original evidence matched."
    if hasattr(item, "certificate"):
        note += " Issued PDF matched."
    if sealed:
        messages.success(request, note + " Submitted fields matched.")
    else:
        messages.warning(
            request, note + " This older result has no original field fingerprint."
        )
    return redirect("result_history", pk=item.work.receipt.lab_id)


def attach_links(a, page):
    """Resolve page targets in one site-scoped lookup, without reading result values."""
    targets = {event.target for event in page}
    ids = [int(t.split(":")[1]) for t in targets if t.startswith("science.Result:")]
    certs = [t.split(":")[1] for t in targets if t.startswith("science.Certificate:")]
    if not ids and not certs:
        return
    links = {}
    for pk, cert, lab in (
        results(a)
        .filter(Q(pk__in=ids) | Q(certificate__pk__in=certs))
        .values_list("pk", "certificate__pk", "work__receipt__lab_id")
    ):
        links[f"science.Result:{pk}"] = lab
        if cert:
            links[f"science.Certificate:{cert}"] = lab
    for event in page:
        event.lab = links.get(event.target)
