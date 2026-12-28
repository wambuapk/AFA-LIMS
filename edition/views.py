from django import forms
from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from intake.models import Receipt
from intake.views import INTAKE, SERVICES, cases, samples
from science.models import CorrectiveAction, Impact, Resource, Run
from science.views import assigned, permitted_reports
from staff.access import R, restricted
from staff.models import record

from . import registers
from . import work as work_views
from .insights import READERS
from .qa_roles import QA_TRACKS

WORKSPACE = [
    ("overview", "Overview", "layout-dashboard"),
    ("requests", "Sampling", "clipboard-list"),
    ("samples", "Samples", "test-tubes"),
    ("analysis", "Lab work", "microscope"),
    ("reports", "Reports", "file-check-2"),
]
MANAGEMENT = [
    ("quality", "Quality control", "shield-check"),
    ("equipment", "Equipment", "ruler"),
    ("inventory", "Inventory", "boxes"),
    ("documents", "Documents", "library-big"),
    ("staff", "Staff roles", "user-round-check"),
    ("audit", "Audit trail", "history"),
]
# Descriptions for the public tour only. Access checks remain server-side.
STAFF_ROLES = [
    (R.OFFICER, "Register field samples for reception and track issued reports."),
    (R.RECEPTION, "Check arrivals, label samples and record custody."),
    (R.SUPERVISOR, "Decide on receipt discrepancies and assign work."),
    (R.ANALYST, "Perform assigned tests and submit results within scope."),
    (R.REVIEW, "Independently check the evidence and quality controls."),
    (R.SIGN, "Release reviewed reports under written signing authority."),
    (R.QUALITY, "Manage quality records, resources and corrective actions."),
    (R.MANAGER, "Monitor aggregate workload for the laboratory."),
    (R.ICT, "Support accounts and recovery without case access."),
    (R.AUDIT, "Inspect evidence for granted cases until access expires."),
]
TABS = [
    ("All work", "all"),
    ("Due today", "today"),
    ("Overdue", "overdue"),
    ("On hold", "hold"),
]
STAGES = [
    ("Sampling", "map-pin"),
    ("Receipt", "package-check"),
    ("Acceptance", "circle-check"),
    ("Analysis", "microscope"),
    ("Review", "clipboard-check"),
    ("Release", "file-check-2"),
    ("Sample disposal", "trash-2"),
]
ICONS = {
    "register": "clipboard-list",
    "received": "package-check",
    "reports": "file-search",
    "issues": "shield-alert",
    "new": "plus",
    "notifications": "bell",
    "runs": "microscope",
    "resources": "shield-check",
    "imports": "library-big",
    "summary": "chart-no-axes-combined",
    "audit": "history",
}


def preview_data(offline=False):
    return {
        "preview": True,
        "offline": offline,
        "section": "overview",
        "landing": "#overview",
        "groups": [
            (label, [(*item, "#" + item[0]) for item in items])
            for label, items in (("Workspace", WORKSPACE), ("Management", MANAGEMENT))
        ],
        "today": timezone.localdate(),
        "tabs": TABS,
        "queue": "all",
        "stages": STAGES,
        "staff_roles": STAFF_ROLES,
        "qa_tracks": QA_TRACKS,
        "capacities": ("Primary", "Deputy"),
        "actions": [
            ("Start sampling", "plus", "#new"),
            ("Scan label", "scan-line", "#scan"),
        ],
        "stats": [
            ("Expected samples", "truck", "gold", None, "#samples/expected"),
            ("Samples received", "package-check", "blue", None, "#samples/received"),
            ("In analysis", "flask-conical", "violet", None, "#analysis"),
            ("Reports issued", "file-check-2", "green", None, "#reports"),
        ],
        "shortcuts": [
            (
                "Receive a sample",
                "Check an expected arrival",
                "package-plus",
                "#receive",
            ),
            (
                "Enter results",
                "Open an assigned worksheet",
                "clipboard-pen",
                "#analysis",
            ),
            ("Find a report", "Check the current version", "file-search", "#reports"),
            ("Log a quality issue", "Record a nonconformity", "shield-alert", "#capa"),
        ],
    }


def welcome(request):
    if request.user.is_authenticated:
        return redirect("login")
    return render(request, "overview.html", preview_data())


def navigation(request):
    a = getattr(request, "assignment", None)
    current = request.resolver_match.url_name if request.resolver_match else ""
    links = (
        [("home", "Overview", "layout-dashboard")]
        if a
        else [
            ("welcome", "Explore workspace", "layout-dashboard"),
            ("login", "Staff sign in", "log-in"),
        ]
    )
    if a:
        for route, label, _, _ in SERVICES.get(a.role, []):
            links.append((route, label, ICONS[route]))
        if a.role in INTAKE:
            links.append(("notifications", "Notifications", "bell"))
        if a.role == R.CLIENT:
            links = [("portal", "Client workspace", "file-check-2")]
        if a.role == R.QUALITY:
            links += [
                ("resource_new", "Add resource", "plus"),
                ("capa", "Corrective action", "shield-alert"),
            ]
        if a.role == R.RECEPTION:
            links.insert(1, ("scan_label", "Scan label", "scan-line"))
        if a.role == R.SUPERVISOR:
            links.insert(1, ("register", "Expected arrivals", "truck"))
        if a.role in (R.ANALYST, R.SUPERVISOR):
            links.insert(1, ("workflow", "Laboratory workflow", "workflow"))
        if a.role in work_views.ROLES:
            links.insert(1, ("lab_work", "Lab work", "clipboard-pen"))
        if a.role in READERS:
            links.extend(
                [
                    ("insights", "Analytics", "chart-no-axes-combined"),
                    ("archive", "Scheduled reports", "calendar-clock"),
                ]
            )
        if a.role == R.ICT:
            links = [
                ("controls", "ICT controls", "settings"),
                ("account_requests", "Privacy requests", "user-round-check"),
            ]
        elif a.role == R.MANAGER:
            links = [link for link in links if link[0] != "home"]
        if a.role != R.CLIENT:
            links.append(("iso_register", "Quality Reviews", "shield-check"))
        if a.role not in (R.CLIENT, R.AUDIT):
            links.append(("audit_trail", "Audit Trail", "history"))
        if current in ("result_history", "verify_result"):
            current = "audit_trail"
    tier = (
        "Management"
        if a and a.role == R.MANAGER
        else "ICT"
        if a and a.role == R.ICT
        else "Laboratory"
        if a and a.role in (*READERS, R.RECEPTION, R.QUALITY, R.REVIEW, R.SIGN)
        else "Workspace"
    )
    groups = [
        (
            tier,
            [
                (k, l, g, reverse(k))
                for k, l, g in links
                if not (a and a.role == R.SUPERVISOR and k == "received")
            ],
        )
    ]
    if a and a.role in registers.READERS:
        groups.append(("Registers", registers.links(a.role)))
    return {
        "demo": getattr(settings, "DEMO_ONLY", False),
        "groups": groups,
        "section": current,
        "landing": reverse("home" if a else "welcome"),
        "can_intake": bool(a and a.role in INTAKE),
    }


@restricted()
def home(request):
    a = request.assignment
    role = a.role
    if role == R.ICT:
        return redirect("controls")
    if role == R.MANAGER:
        return redirect("insights")
    if role == R.CLIENT:
        return redirect("portal")
    if role == R.ANALYST:
        totals = assigned(a).aggregate(total=Count("pk"), submitted=Count("result"))
        record(a, a, "Analyst overview viewed")
        return render(
            request,
            "analyst.html",
            {
                "today": timezone.localdate(),
                "stages": STAGES,
                "stats": [
                    ("Assigned worksheets", "microscope", "blue", totals["total"]),
                    (
                        "Awaiting submission",
                        "clipboard-list",
                        "gold",
                        totals["total"] - totals["submitted"],
                    ),
                    ("Submitted", "circle-check", "green", totals["submitted"]),
                ],
            },
        )
    if role not in INTAKE:
        if role in SERVICES:
            return redirect(SERVICES[role][0][0])
        return render(request, "support.html")
    today = timezone.localdate()
    submitted = samples(a).filter(case__submitted__isnull=False)
    expected = submitted.filter(receipt__isnull=True)
    received = submitted.filter(receipt__isnull=False)
    pending = received.filter(receipt__decision__isnull=True)
    issues = pending.exclude(receipt__differences=[])
    queue = request.GET.get("queue", "all")
    if queue not in {k: l for l, k in TABS}:
        queue = "all"
    priority = request.GET.get("priority", "")
    if priority not in ("urgent", "routine"):
        priority = ""
    work = {R.OFFICER: submitted, R.RECEPTION: expected, R.SUPERVISOR: pending}[role]
    drafts = cases(a).filter(submitted=None) if role == R.OFFICER else cases(a).none()
    if queue == "hold":
        work, drafts = issues, drafts.none()
    elif queue == "today":
        work, drafts = work.filter(case__due=today), drafts.filter(due=today)
    elif queue == "overdue":
        work, drafts = work.filter(case__due__lt=today), drafts.filter(due__lt=today)
    if priority:
        work, drafts = (
            work.filter(case__priority=priority),
            drafts.filter(priority=priority),
        )
    entries = []
    for d in drafts.order_by("due", "pk")[:10]:
        entries.append(
            (
                d.due,
                d.reference,
                "Draft",
                d.priority,
                reverse("detail", args=[d.pk]),
                "Continue",
                str(d.pk),
            )
        )
    for s in work.order_by("case__due", "pk")[:10]:
        receipt = getattr(s, "receipt", None)
        status = receipt.status if receipt else "Awaiting arrival"
        link, action = reverse("detail", args=[s.case_id]), "View sample"
        if role == R.RECEPTION and not receipt:
            link, action = reverse("receive", args=[s.pk]), "Receive"
        elif (
            role == R.SUPERVISOR
            and receipt
            and a.user_id not in (s.case.owner.user_id, receipt.receiver.user_id)
        ):
            link, action = reverse("decide", args=[receipt.pk]), "Review"
        entries.append(
            (s.case.due, s.identifier, status, s.case.priority, link, action, s.pk)
        )
    entries = sorted(entries, key=lambda t: t[0])[:10]
    record(
        a,
        a,
        "Work queue viewed",
        rows=[e[-1] for e in entries],
        queue=queue,
        priority=priority,
    )
    services = [
        *SERVICES[role],
        ("notifications", "Notifications", "Check deadlines and updates", "bell"),
    ]
    actions = [(label, ICONS[key], reverse(key)) for key, label, *_ in services[:2]]
    if role == R.RECEPTION:
        actions[1] = ("Scan label", "scan-line", reverse("scan_label"))
    stats = [
        (
            "Submitted samples" if role == R.OFFICER else "Expected samples",
            "truck",
            "gold",
            (submitted if role == R.OFFICER else expected).count(),
            reverse("register"),
        ),
        (
            "Samples received",
            "package-check",
            "blue",
            received.count(),
            reverse("received"),
        ),
        ("Discrepancies", "shield-alert", "violet", issues.count(), reverse("issues")),
    ]
    return render(
        request,
        "overview.html",
        {
            "today": today,
            "now": timezone.now(),
            "stages": STAGES if role == R.SUPERVISOR else (),
            "stats": stats,
            "tabs": TABS,
            "queue": queue,
            "priority": priority,
            "actions": actions,
            "shortcuts": [
                (label, desc, ICONS[key], reverse(key))
                for key, label, desc, _ in services
            ],
            "work": [
                {
                    "name": name,
                    "detail": f"{status} · {pr.title()} · Due {due:%d %b %Y}",
                    "href": url,
                    "next": act,
                }
                for due, name, status, pr, url, act, _ in entries
            ],
            "empty_title": "No matching tasks"
            if queue != "all" or priority
            else "Your queue is empty",
            "empty_note": "Change your filters or check the register."
            if queue != "all" or priority
            else "New sample tasks will appear here.",
            "definition": "Sample totals cover your registered samples, excluding drafts. Expected samples have no receipt. Discrepancies await a decision. The queue lists up to ten items by due date. On hold shows unresolved receipt differences.",
        },
    )


@restricted(R.ANALYST, R.SUPERVISOR)
def workflow(request):
    responsibilities = [
        (
            "Sampling officer",
            "Record the field sample ID, collection site and time, officer reference, commodity, lot, seal, quantity and condition. Confirm the agreed scope and test type. Retain both agreement review and sampling references. The sample then awaits receipt.",
        ),
        (
            "Reception",
            "Reception records arrival, assigns a laboratory ID and starts the custody history.",
        ),
        (
            "Supervisor",
            "The supervisor reviews discrepancies and records the acceptance decision and reasons.",
        ),
        (
            "Analyst",
            "Use My worksheets to find your assignments, verify calibration and record traceability, environmental evidence and measurement uncertainty.",
        ),
        (
            "Technical reviewer",
            "An independent reviewer checks raw data, QC, uncertainty, calculations and any conformity rule, then records approval or a reason for return.",
        ),
        (
            "Signatory",
            "An authorised signatory releases the reviewed version within the approved scope and checks any statement against the agreed specification and rule. Dispatch and delivery confirmation are tracked separately.",
        ),
        (
            "Supervisor and waste officer",
            "Retain the sample for the approved number of days for its type and test after result release. Confirm all repeats are complete and no hold, complaint or investigation is active. Record disposal only after it occurs.",
        ),
    ]
    return render(
        request,
        "workflow.html",
        {
            "steps": [
                (*stage, *duty)
                for stage, duty in zip(STAGES, responsibilities, strict=True)
            ],
            "own_stage": "Analysis"
            if request.assignment.role == R.ANALYST
            else "Acceptance",
        },
    )


class LabelForm(forms.Form):
    token = forms.UUIDField(
        label="Scan the QR label or enter its opaque code",
        widget=forms.TextInput(
            attrs={"autofocus": True, "autocomplete": "off", "spellcheck": "false"}
        ),
    )


@restricted(R.RECEPTION)
def scan_label(request):
    a = request.assignment
    form = LabelForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        receipt = Receipt.objects.filter(
            sample__case__in=cases(a), token=form.cleaned_data["token"]
        ).first()
        if receipt:
            record(a, receipt, "Label located")
            return redirect("detail", receipt.sample.case_id)
        record(a, a, "Label not located")
        form.add_error(
            "token", "No matching label in your laboratory. No movement recorded."
        )
    return render(
        request,
        "edit.html",
        {"title": "Scan label", "form": form, "button": "Find sample", "lookup": True},
    )


def page_of(request, qs):
    return Paginator(qs, 25).get_page(request.GET.get("page"))


@restricted(R.OFFICER)
def reports(request):
    a = request.assignment
    q = request.GET.get("q", "").strip()[:80]
    status = request.GET.get("status", "current")
    if status not in ("current", "previous", "impacted"):
        status = "current"
    qs = (
        permitted_reports(a)
        .filter(
            Q(id__icontains=q)
            | Q(result__work__receipt__sample__case__reference__icontains=q)
        )
        .annotate(affected=Exists(Impact.objects.filter(certificate=OuterRef("pk"))))
        .defer("pdf")
        .select_related("result__work__receipt__sample__case", "withdrawal")
        .prefetch_related("deliveries")
    )
    if status == "previous":
        qs = qs.filter(Q(withdrawal__isnull=False) | Q(replacement__isnull=False))
    else:
        qs = qs.filter(withdrawal=None, replacement=None, affected=status == "impacted")
    page = page_of(request, qs.order_by("-issued", "pk"))
    record(
        a, a, "Report register viewed", status=status, rows=[str(c.pk) for c in page]
    )
    return render(
        request,
        "reports.html",
        {
            "status": status,
            "page": page,
            "q": q,
            "report_tabs": [
                ("current", "Current"),
                ("previous", "Previous versions"),
                ("impacted", "Under assessment"),
            ],
        },
    )


RESOURCES = [
    ("instrument", "Equipment"),
    ("lot", "Inventory"),
    ("document", "Documents"),
    ("method", "Methods"),
    ("checks", "Run checks"),
    ("actions", "Corrective actions"),
]


@restricted(R.QUALITY)
def resources(request):
    a = request.assignment
    tab = request.GET.get("tab", "instrument")
    if tab not in dict(RESOURCES):
        tab = "instrument"
    q = request.GET.get("q", "").strip()[:100]
    if tab == "checks":
        qs = (
            Run.objects.filter(site=a.site, method__code__icontains=q)
            .select_related("method")
            .order_by("-pk")
        )
    elif tab == "actions":
        qs = CorrectiveAction.objects.filter(
            site=a.site, finding__icontains=q
        ).order_by("closed", "due", "pk")
    else:
        qs = (
            Resource.objects.filter(site=a.site, kind=tab)
            .filter(Q(code__icontains=q) | Q(version__icontains=q))
            .order_by("until", "pk")
        )
    page = page_of(request, qs)
    record(a, a, "Quality register viewed", tab=tab, rows=[r.pk for r in page])
    return render(
        request,
        "resources.html",
        {"tab": tab, "tabs": RESOURCES, "page": page, "q": q, "now": timezone.now()},
    )
