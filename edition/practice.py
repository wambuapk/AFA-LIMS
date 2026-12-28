"""Owner-only work log practice. Never create cases, test results or authorisations."""

from decimal import Decimal
from uuid import uuid4

from django import forms
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters

from staff.access import R, restricted

from .work_forms import PHASES, STEPS

if not getattr(settings, "DEMO_ONLY", False):
    raise ImproperlyConfigured("Practice is isolated from staff records.")


TERMINAL = {"rejected": "Sample rejected", "disposed": "Disposal recorded in demo"}


def advance(step, data):
    if step == "decision" and data["outcome"] == "reject":
        return "rejected"
    if (step == "qc" and not data["passed"]) or (
        step == "review" and not data["approved"]
    ):
        return "assign"
    if step == "disposal":
        return "disposed"
    keys = list(STEPS)
    return keys[keys.index(step) + 1]


def resume(case):
    """Keep older practice sessions usable without rewriting their history."""
    previous = case.get("request", {})
    sampling = case.get("sampling", previous)
    case["sampling"] = {
        **sampling,
        "service": sampling.get("service") or previous.get("service"),
    }
    if case["next"] == "published":
        case["next"] = "disposal"
    if case["next"] == "request":
        case["next"] = "receipt"


def validate_step(form, step, case):
    if not form.is_valid():
        return
    d = form.cleaned_data
    sampling = case["sampling"]
    if step == "receipt":
        case["differences"] = [
            k
            for k in ("identifier", "seal", "quantity", "unit", "condition")
            if k != "quantity" and d[k] != sampling[k]
        ]

        if d["quantity"] != Decimal(sampling["quantity"]):
            case["differences"].append("quantity")
    if step == "decision" and case.get("differences") and d["outcome"] == "accept":
        form.add_error(
            "outcome", "Differences require qualified acceptance or rejection."
        )
    if (
        step == "analysis"
        and sampling.get("collected")
        and d.get("started")
        and d["started"] < forms.DateTimeField().clean(sampling["collected"])
    ):
        form.add_error("started", "Work cannot precede collection.")


def append_step(case, step, form):
    d = form.cleaned_data
    values = {}
    display = []
    for name, field in form.fields.items():
        value = d.get(name)
        if value is None or value == "":
            continue
        if isinstance(field, forms.DateTimeField):
            value = timezone.localtime(value).isoformat(timespec="minutes")
        values[name] = str(value)
        text = (
            dict(field.choices).get(form[name].value(), value)
            if isinstance(field, forms.ChoiceField)
            else value
        )
        if isinstance(text, bool):
            text = "Confirmed" if text else "No"
        display.append((form[name].label, str(text)))
    now = timezone.localtime().strftime("%d %b %Y, %H:%M EAT")
    if step == "receipt":
        if "service" in d:
            case["sampling"]["service"] = d["service"]
        case["lab_id"] = "DEMO-" + uuid4().hex[:12].upper()
        display.append(("Laboratory ID", case["lab_id"]))
    if step == "publish":
        case["issued"] = timezone.now().isoformat()
    if step == "assign":
        for key in ("qc", "analysis", "review"):
            case.pop(key, None)
    case[step] = values
    case["log"].append(
        {"title": STEPS[step][0], "role": STEPS[step][1], "at": now, "fields": display}
    )
    case["next"] = advance(step, d)
    if case["next"] == "assign" and step in ("qc", "review"):
        case["return_reason"] = values["reason"]
    else:
        case.pop("return_reason", None)


@sensitive_post_parameters()
@restricted(R.ANALYST, R.SUPERVISOR)
def work(request):
    # Session ownership is critical because demonstration logins are shared.
    session_key = f"practice_{request.assignment.pk}"
    cases = request.session.get(session_key, {})
    key = request.GET.get("case", "")
    base = reverse("lab_work")
    preview = request.GET.get("preview")
    if preview:
        if preview not in STEPS or request.method == "POST":
            raise Http404
        return redirect("draft_editor", key="work-" + preview)
    if not key:
        if request.method == "POST":
            raise Http404
        cases = {k: v.copy() for k, v in cases.items()}
        for case in cases.values():
            resume(case)
            stage = case["next"]
            case["status"] = TERMINAL[stage] if stage in TERMINAL else STEPS[stage][0]
        return render(
            request,
            "practice.html",
            {
                "cases": list(reversed(cases.items())),
                "steps": PHASES,
                "forms_by_stage": [
                    (i, key, STEPS[key])
                    for i, (_, keys) in enumerate(PHASES, 1)
                    for key in keys
                ],
            },
        )
    if key == "new":
        case = {"next": "sampling", "log": []}
    elif key in cases:
        case = cases[key]
        resume(case)
    else:
        raise Http404
    step = case["next"]
    index = next((i for i, (_, keys) in enumerate(PHASES, 1) if step in keys), None)
    form = None
    if request.method == "POST" and (
        step == "disposal"
        or step not in STEPS
        or request.POST.get("step") != step
        or request.POST.get("revision") != str(len(case["log"]))
    ):
        return render(request, "practice_conflict.html", status=409)
    if step in STEPS and step != "disposal":
        form = STEPS[step][2](request.POST if request.method == "POST" else None)
        if step == "receipt" and not case["sampling"].get("service"):
            # A sampling record saved by the old first step has no test type yet.
            form.fields["service"] = forms.CharField(label="Test type", max_length=160)
        if request.method == "POST":
            validate_step(form, step, case)
            if form.is_valid() and key == "new":
                if len(cases) >= 20:
                    form.add_error(
                        None, "Practice limit reached. Sign out to end this session."
                    )
                elif any(
                    row.get("sampling", row.get("request", {}))
                    .get("identifier", "")
                    .casefold()
                    == form.cleaned_data["identifier"].casefold()
                    and row.get("sampling", row.get("request", {})).get("collected")
                    == timezone.localtime(form.cleaned_data["collected"]).isoformat(
                        timespec="minutes"
                    )
                    for row in cases.values()
                ):
                    form.add_error(
                        "identifier",
                        "This sample ID and collection time are already recorded. Open the existing entry.",
                    )
            if form.is_valid() and len(case["log"]) >= 60:
                form.add_error(None, "This practice history has reached its limit.")
            if form.is_valid():
                append_step(case, step, form)
                if key == "new":
                    key = uuid4().hex
                cases[key] = case
                request.session[session_key] = cases
                return redirect(base + "?case=" + key)
    return render(
        request,
        "practice.html",
        {
            "case": case,
            "step": step,
            "stage": STEPS.get(step),
            "index": index,
            "case_key": key,
            "steps": PHASES,
            "form": form,
            "terminal": TERMINAL.get(step),
        },
    )
