"""Administrative tracking under FSL-SOP-010. No automatic disposal."""

from datetime import datetime, timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from intake.models import Hold
from science.models import Impact, RetentionRule, SampleDisposal, Work
from science.views import assigned
from staff.access import R, restricted
from staff.date_widgets import EventTimeInput
from staff.models import record

from .work_forms import DisposalForm


class RuleForm(forms.Form):
    commodity = forms.CharField(label="Sample type or matrix", max_length=120)
    service = forms.CharField(label="Test type", max_length=160)
    days = forms.IntegerField(
        label="Retention period (days)", min_value=1, max_value=365000
    )
    approval = forms.CharField(
        label="Approved policy or contract reference", max_length=160
    )


class PreviewForm(forms.Form):
    rule = forms.ChoiceField(label="Sample type and test")
    released = forms.DateTimeField(
        label="Result release · EAT", widget=EventTimeInput()
    )

    def clean_released(self):
        value = self.cleaned_data["released"]
        if value > timezone.now():
            raise forms.ValidationError("Release cannot be in the future.")
        return value


def match_key(commodity, service):
    return tuple(" ".join(x.casefold().split()) for x in (commodity, service))


def applicable(versions, released):
    # New rules can extend an existing retention period but never shorten it.
    candidates = []
    for version in versions:  # newest first
        candidates.append(version)
        if version.created <= released:
            break
    return max(candidates, key=lambda r: r.days, default=None)


def schedule(released, rule, blocked, now):
    due = released + timedelta(days=rule.days) if rule and released else None
    if blocked:
        return due, "On hold"
    if not released:
        return None, "Check release time"
    if not due:
        return None, "Period required"
    return due, "Retained" if now < due else "Due for review"


def policies(request, demo):
    a = request.assignment
    groups = {}
    if demo:
        rules = [
            RetentionRule(**item, created=datetime.fromisoformat(stamp))
            for stamp, item in reversed(request.session.get(f"periods_{a.pk}", []))
        ]
    else:
        rules = RetentionRule.objects.filter(site=a.site).order_by("-created", "-pk")
    for rule in rules:
        groups.setdefault(match_key(rule.commodity, rule.service), []).append(rule)
    return groups


def staff_rows(a, selected, *, pending_only=False):
    work = (
        assigned(a)
        if a.role == R.ANALYST
        else Work.objects.filter(
            receipt__sample__case__policy__site=a.site, run__site=a.site, revision=None
        )
    )
    work = (
        work.filter(result__certificate__isnull=False)
        .select_related(
            "receipt__sample",
            "receipt__decision",
            "run",
            "result__certificate__withdrawal",
            "result__certificate__replacement",
            "receipt__disposal__rule",
        )
        .only(
            "receipt__lab_id",
            "receipt__sample__commodity",
            "receipt__sample__service",
            "receipt__decision__outcome",
            "receipt__disposal__disposed",
            "receipt__disposal__officer",
            "receipt__disposal__reference",
            "receipt__disposal__rule__days",
            "receipt__disposal__rule__approval",
            "run__held",
            "result__certificate__issued",
            "result__certificate__withdrawal__id",
            "result__certificate__replacement__id",
        )
        .annotate(
            active_hold=Exists(
                Hold.objects.filter(receipt_id=OuterRef("receipt_id"), released=None)
            ),
            impacted=Exists(
                Impact.objects.filter(
                    certificate_id=OuterRef("result__certificate__pk")
                )
            ),
        )
    )
    if pending_only:
        work = work.filter(receipt__disposal=None)
    if selected:
        work = work.filter(pk=selected).select_for_update(
            of=("self", "receipt", "run", "result__certificate")
        )
    for w in work.order_by("-result__certificate__issued"):
        r = w.receipt
        cert = w.result.certificate
        done = getattr(r, "disposal", None)
        yield {
            "key": str(w.pk),
            "lab": str(r.lab_id),
            "commodity": r.sample.commodity,
            "service": r.sample.service,
            "released": cert.issued,
            "work": w,
            "done": done,
            "blocked": not hasattr(r, "decision")
            or r.decision.outcome not in ("accept", "qualified")
            or w.active_hold
            or w.run.held
            or hasattr(cert, "withdrawal")
            or hasattr(cert, "replacement")
            or w.impacted,
        }


def practice_rows(request, selected):
    cases = request.session.get(f"practice_{request.assignment.pk}", {})
    for key, case in reversed(cases.items()):
        if (selected and key != selected) or "publish" not in case:
            continue
        sample = case.get("sampling", case.get("request", {}))
        released = case.get("issued")
        yield {
            "key": key,
            "lab": case["lab_id"],
            "commodity": sample["commodity"],
            "service": sample.get("service")
            or case.get("request", {}).get("service", ""),
            "released": datetime.fromisoformat(released) if released else None,
            "blocked": False,
            "done": case.get("disposal"),
            "case": case,
        }


def assess(row, groups, now):
    versions = groups.get(match_key(row["commodity"], row["service"]), [])
    rule = applicable(versions, row["released"]) if row["released"] else None
    if row["done"] and "work" in row:
        rule = row["done"].rule
    due, status = schedule(row["released"], rule, row["blocked"], now)
    row.update(rule=rule, due=due, status="Disposed" if row["done"] else status)


def save_confirmation(request, row, form, demo):
    data = form.cleaned_data
    a = request.assignment
    if demo:
        from .practice import append_step

        append_step(row["case"], "disposal", form)
        request.session.modified = True
    else:
        work = row["work"]
        entry = SampleDisposal.objects.create(
            receipt=work.receipt,
            certificate=work.result.certificate,
            rule=row["rule"],
            due=row["due"],
            disposed=data["disposed"],
            recorded_by=a,
            officer=data["officer"],
            reference=data["reference"],
        )
        record(
            a,
            work.receipt,
            "Sample disposal confirmed",
            disposal=entry.pk,
            rule=entry.rule_id,
            checks_complete=True,
        )


@sensitive_post_parameters()
@restricted(R.QUALITY, R.SUPERVISOR, R.ANALYST)
@require_http_methods(["GET", "POST"])
def register(request):
    a = request.assignment
    demo = getattr(settings, "DEMO_ONLY", False)
    can_set = demo or a.role == R.QUALITY
    can_record = demo or a.role == R.SUPERVISOR
    action = request.POST.get("action") if request.method == "POST" else None
    if request.method == "POST" and action not in ("rule", "preview", "confirm"):
        raise Http404
    groups = policies(request, demo)
    current = {
        str(items[0].pk or i): items[0] for i, items in enumerate(groups.values(), 1)
    }
    form = RuleForm(request.POST if action == "rule" else None, prefix="period")
    if action == "rule":
        if not can_set:
            raise PermissionDenied
        if form.is_valid():
            values = form.cleaned_data
            if demo:
                key = f"periods_{a.pk}"
                versions = request.session.get(key, [])
                if len(versions) >= 100:
                    form.add_error(None, "The practice session is full.")
                else:
                    request.session[key] = [
                        *versions,
                        (timezone.now().isoformat(), values),
                    ]
            else:
                rule = RetentionRule.objects.create(site=a.site, author=a, **values)
                record(
                    a, rule, "Approved sample retention period recorded", days=rule.days
                )
            if not form.errors:
                messages.success(request, "Retention period saved.")
                return redirect("disposal")
    preview = PreviewForm(request.POST if action == "preview" else None, prefix="check")
    preview.fields["rule"].choices = [("", "Select a period")] + [
        (k, f"{v.commodity} · {v.service} · {v.days} days") for k, v in current.items()
    ]
    estimate = None
    now = timezone.now()
    if preview.is_valid():
        selected_rule = current[preview.cleaned_data["rule"]]
        estimate, _ = schedule(
            preview.cleaned_data["released"], selected_rule, False, now
        )
    selected = request.GET.get("entry", "")
    if (
        selected
        and not demo
        and (not selected.isascii() or not selected.isdigit() or len(selected) > 18)
    ):
        raise Http404
    if action == "confirm" and (not selected or not can_record):
        raise PermissionDenied
    q = request.GET.get("q", "").strip().casefold()[:120] if not selected else ""
    rows = []
    source = practice_rows(request, selected) if demo else staff_rows(a, selected)
    for row in source:
        if q and not any(
            q in row[k].casefold() for k in ("lab", "commodity", "service")
        ):
            continue
        assess(row, groups, now)
        rows.append(row)
    if selected and not rows:
        raise Http404
    if selected and can_record and rows[0]["status"] == "Due for review":
        row = rows[0]
        confirmation = DisposalForm(request.POST if action == "confirm" else None)
        row["form"] = confirmation
        if confirmation.is_valid():
            if confirmation.cleaned_data["disposed"] < row["due"]:
                confirmation.add_error(
                    "disposed", "The approved retention period had not ended."
                )
            else:
                save_confirmation(request, row, confirmation, demo)
                messages.success(request, "Sample disposal recorded.")
                return redirect("disposal")
    elif action == "confirm":
        raise PermissionDenied
    rows.sort(key=lambda r: (bool(r["done"]), r["due"] or now))
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    if not demo:
        record(a, a, "Sample disposal register viewed", rows=[r["key"] for r in page])
    return render(
        request,
        "disposal.html",
        {
            "page": page,
            "q": q,
            "selected": selected,
            "can_record": can_record,
            "period_form": form if can_set else None,
            "periods": current.values(),
            "calculator": preview,
            "estimate": estimate,
        },
    )
