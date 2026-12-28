"""Laboratory quality reviews. Scope evidence stays within the site."""

from datetime import date, datetime, timedelta
from io import BytesIO

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from science.models import ClauseReview
from staff.access import R, restricted
from staff.models import record

from .drafts import READERS, ROLE_STEPS
from .form_library import TITLES
from .offline import XLSX, text_cell
from .standards import CONTROLS, FORM_MAP, SECTIONS

STAFF = tuple(r for r in R if r != R.CLIENT)
EDITORS = (R.QUALITY, R.SUPERVISOR)
STATES = {
    "pending": "Awaiting review",
    **dict(ClauseReview._meta.get_field("status").choices),
}


def may_edit(role, clause):
    return role in EDITORS or (role == R.ICT and clause == "7.11")


class Assessment(forms.ModelForm):
    days = forms.IntegerField(
        label="Days to complete the action",
        min_value=0,
        max_value=3650,
        required=False,
        help_text="Required for an open action. Use 0 for today.",
    )

    class Meta:
        model = ClauseReview
        fields = ("status", "procedure", "owner", "evidence", "reason")
        labels = {  # noqa: RUF012
            "procedure": "Procedure and revision reference",
            "owner": "Responsible person reference",
            "evidence": "Evidence or scope approval reference",
            "reason": "Outstanding action or reason for this assessment",
        }
        widgets = {"reason": forms.Textarea(attrs={"rows": 3})}  # noqa: RUF012

    def clean(self):
        data = super().clean()
        if data.get("status") == "gap":
            if data.get("days") is None:
                self.add_error("days", "Set a deadline for the action.")
        elif data.get("status"):
            if not data.get("evidence"):
                self.add_error(
                    "evidence",
                    "Cite the evidence or approved justification for exclusion.",
                )
            if data.get("days") is not None:
                self.add_error("days", "Only an open action can have a deadline.")
        return data


def session_key(a):
    return f"iso_reviews_{a.site_id}_{a.pk}"


def entries(request, clause=None):
    a = request.assignment
    if getattr(settings, "DEMO_ONLY", False):
        for data in reversed(request.session.get(session_key(a), [])):
            if clause and data["clause"] != clause:
                continue
            row = ClauseReview(**data)
            row.recorded = datetime.fromisoformat(row.recorded)
            if row.due:
                row.due = date.fromisoformat(row.due)
            yield row
        return
    rows = ClauseReview.objects.filter(site=a.site)
    if clause:
        if may_edit(a.role, clause):
            yield from rows.filter(clause=clause).order_by("-version")
        return
    if a.role not in (*EDITORS, R.ICT, R.MANAGER):
        return
    if a.role == R.ICT:
        rows = rows.filter(clause="7.11")
    yield from (
        rows.only("clause", "version", "status", "due")
        .order_by("clause", "-version")
        .distinct("clause")
    )


def latest(request):
    current = {}
    for row in entries(request):
        current.setdefault(row.clause, row)
    return current


def save_review(request, form, clause, version):
    a = request.assignment
    item = form.save(commit=False)
    item.site, item.author = a.site, a
    item.clause, item.version = clause, version
    item.recorded = timezone.now()
    if item.status == "gap":
        item.due = timezone.localdate(item.recorded) + timedelta(
            days=form.cleaned_data["days"]
        )
    if getattr(settings, "DEMO_ONLY", False):
        key = session_key(a)
        past = request.session.get(key, [])
        if len(past) >= 100:
            form.add_error(None, "The practice session is full.")
            return False
        values = {field: getattr(item, field) for field in form.Meta.fields}
        request.session[key] = [
            *past,
            dict(
                values,
                clause=clause,
                version=version,
                recorded=item.recorded.isoformat(),
                due=item.due.isoformat() if item.due else None,
            ),
        ]
    else:
        item.save(force_insert=True)
        record(
            a,
            item,
            "Quality assessment saved",
            clause=clause,
            version=version,
            status=item.status,
        )
    return True


def export(rows, site, demo):
    wb = Workbook()
    ws = wb.active
    ws.title = "Quality Reviews"
    ws.freeze_panes = "B4"
    headers = [
        "Area",
        "Subject",
        "AFA manual",
        "Review prompt",
        "Status",
        "Action due",
        "Procedure",
        "Owner reference",
        "Evidence",
        "Action or reason",
    ]
    ws.merge_cells("A1:J1")
    ws.merge_cells("A2:J2")
    text_cell(
        ws,
        1,
        1,
        f"{site} · Quality Reviews · {'Practice' if demo else 'Internal'} · {timezone.localdate()} EAT",
        "105D47",
        "FFFFFF",
        True,
        14,
    )
    text_cell(
        ws,
        2,
        1,
        "Working copy for review. Complete the blank reference columns offline. Keep in approved storage. Reconcile with the online record.",
    )
    for i, width in enumerate([28, 32, 18, 58, 25, 18, 28, 23, 32, 46], 1):
        ws.column_dimensions[get_column_letter(i)].width = width
        text_cell(ws, 3, i, headers[i - 1], "245347", "FFFFFF", True)
    for i, row in enumerate(rows, 4):
        for j, key in enumerate(
            ("area", "title", "manual", "prompt", "label", "due"), 1
        ):
            text_cell(ws, i, j, row[key])
        ws.row_dimensions[i].height = 60
    ws.row_dimensions[1].height = 32
    ws.row_dimensions[2].height = 30
    ws.auto_filter.ref = f"A3:J{3 + len(rows)}"
    stream = BytesIO()
    wb.save(stream)
    return HttpResponse(
        stream.getvalue(),
        content_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="Quality-Reviews.xlsx"'},
    )


@restricted(*STAFF)
@require_http_methods(["GET", "HEAD"])
def legacy_register(request):
    """Keep saved links working without exposing the retired path in navigation."""
    params = request.GET.copy()
    if "clause" in params:
        params["topic"] = params["clause"]
        del params["clause"]
    return redirect(reverse("iso_register", query=params))


@sensitive_post_parameters()
@restricted(*STAFF)
@require_http_methods(["GET", "POST"])
def register(request):
    a = request.assignment
    selected = request.GET.get("topic", "")
    section = request.GET.get("section", "")
    state = request.GET.get("state", "")
    if (
        (selected and selected not in CONTROLS)
        or (section and section not in SECTIONS)
        or (state and state not in STATES)
    ):
        raise Http404
    allowed = may_edit(a.role, selected)
    history = list(entries(request, selected)) if selected and allowed else []
    version = history[0].version if history else 0
    form = None
    if request.method == "POST":
        if not selected or not allowed or request.POST.get("clause") != selected:
            raise PermissionDenied
        form = Assessment(request.POST)
        if request.POST.get("version") != str(version):
            form.add_error(
                None, "This assessment has changed. Reopen the topic before saving."
            )
        elif form.is_valid() and save_review(request, form, selected, version + 1):
            messages.success(
                request, "Assessment saved. Previous versions remain in the history."
            )
            return redirect(reverse("iso_register") + "?topic=" + selected)
    elif allowed and selected:
        form = Assessment()
    current = latest(request)
    counts = dict.fromkeys(STATES, 0)
    rows = []
    visible_forms = TITLES if a.role in READERS else ROLE_STEPS.get(a.role, ())
    for code, (title, manual, prompt) in CONTROLS.items():
        if a.role == R.ICT and code != "7.11":
            continue
        entry = current.get(code)
        status = entry.status if entry else "pending"
        counts[status] += 1
        if selected and selected != code:
            continue
        if not selected and (
            (section and code[0] != section) or (state and state != status)
        ):
            continue
        related = [
            (key, TITLES[key]) for key in visible_forms if code in FORM_MAP[key].split()
        ]
        rows.append(
            {
                "code": code,
                "area": SECTIONS[code[0]],
                "title": title,
                "manual": manual,
                "prompt": prompt,
                "label": STATES[status]
                if a.role in (*EDITORS, R.ICT, R.MANAGER)
                else "Guidance only",
                "due": entry.due if entry else None,
                "related": related,
                "status": status,
            }
        )
    if selected and not rows:
        raise PermissionDenied
    download = request.method == "GET" and request.GET.get("format") == "xlsx"
    record(
        a,
        a,
        "Implementation checklist downloaded"
        if download
        else "Implementation register viewed",
        clauses=[r["code"] for r in rows],
    )
    if download:
        return export(rows, a.site.name, getattr(settings, "DEMO_ONLY", False))
    query = request.GET.copy()
    query["format"] = "xlsx"
    return render(
        request,
        "iso_register.html",
        {
            "rows": rows,
            "selected": selected,
            "form": form,
            "history": history,
            "version": version,
            "section": section,
            "sections": SECTIONS,
            "state": state,
            "states": STATES,
            "counts": counts,
            "can_monitor": a.role in (*EDITORS, R.ICT, R.MANAGER),
            "download": query.urlencode(),
            "today": timezone.localdate(),
        },
    )
