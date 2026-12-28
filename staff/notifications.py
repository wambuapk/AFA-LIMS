"""Build each user's inbox from live, authorised sources. Never persist message bodies."""

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.module_loading import import_string
from django.views.decorators.http import require_http_methods, require_safe

from intake.models import Clarification, EvidenceGrant, Hold, Notice
from intake.views import INTAKE, cases, samples
from science.models import CorrectiveAction, Work
from science.views import assigned, permitted_reports

from .access import R, restricted
from .models import Event, NotificationRead, record


@dataclass
class Alert:
    key: str
    title: str
    description: str
    url: str
    category: str
    priority: int
    when: str
    unread: bool = True


def digest(value):
    return salted_hmac("lims.notification", value, algorithm="sha256").hexdigest()


class Feed:
    def __init__(self, assignment):
        self.assignment = assignment
        self.now = timezone.now()
        self.today = timezone.localdate(self.now)
        self.items = {}

    def add(
        self, identity, title, description, url, *, due=None, at=None, urgent=False
    ):
        category = "Attention" if urgent else "Update"
        priority = 1 if urgent else 5
        stamp = timezone.localtime(at).strftime("%d %b %Y · %H:%M EAT") if at else ""
        if due:
            delta = (due - self.today).days
            if delta < 0:
                category, priority = "Overdue", 0
            elif delta == 0:
                category, priority = "Due today", 1
            else:
                category, priority = (
                    ("Due tomorrow" if delta == 1 else "Upcoming"),
                    2 if delta <= 1 else 3,
                )
            if urgent and delta > 0:
                category, priority = "Attention", 1
            stamp = due.strftime("%d %b %Y")
        key = digest(f"{self.assignment.pk}/{identity}/{due}/{category}")
        self.items[key] = Alert(key, title, description, url, category, priority, stamp)


def intake_items(feed):
    a = feed.assignment
    notices = (
        Notice.objects.filter(case__in=cases(a))
        .select_related("case", "decision")
        .order_by("-at")
    )
    for n in notices:
        feed.add(
            f"decision/{n.pk}",
            n.decision.get_outcome_display(),
            n.case.reference,
            reverse("detail", args=[n.case_id]),
            at=n.at,
            urgent=n.decision.outcome != "accept",
        )
    if a.role == R.OFFICER:
        for draft in (
            cases(a)
            .filter(submitted=None, due__lte=feed.today + timedelta(days=7))
            .order_by("due")
        ):
            feed.add(
                f"draft/{draft.pk}",
                "Complete sampling draft",
                draft.reference,
                reverse("detail", args=[draft.pk]),
                due=draft.due,
            )
    if a.role == R.RECEPTION:
        for item in samples(a).filter(receipt=None).order_by("case__due"):
            feed.add(
                f"arrival/{item.pk}",
                "Expected sample",
                item.identifier,
                reverse("receive", args=[item.pk]),
                due=item.case.due,
            )
    if a.role == R.SUPERVISOR:
        waiting = (
            samples(a)
            .filter(receipt__isnull=False, receipt__decision=None)
            .exclude(case__owner__user_id=a.user_id)
            .exclude(receipt__receiver__user_id=a.user_id)
        )
        for item in waiting.order_by("case__due"):
            r = item.receipt
            feed.add(
                f"arrival-review/{r.pk}",
                "Review receipt differences"
                if r.differences
                else "Review sample receipt",
                item.identifier,
                reverse("decide", args=[r.pk]),
                due=item.case.due,
                urgent=bool(r.differences),
            )
        ready = (
            samples(a)
            .filter(
                receipt__decision__outcome__in=("accept", "qualified"),
                receipt__disposal=None,
            )
            .exclude(receipt__in=Work.objects.values("receipt_id"))
            .exclude(
                receipt__in=Hold.objects.filter(released=None).values("receipt_id")
            )
        )
        for item in ready.order_by("case__due"):
            feed.add(
                f"allocate/{item.pk}",
                "Assign laboratory work",
                item.identifier,
                reverse("allocate", args=[item.receipt.pk]),
                due=item.case.due,
            )


def common_items(feed):
    a = feed.assignment
    near = feed.today + timedelta(days=30)
    if timezone.localdate(a.ends) <= near:
        feed.add(
            f"access/{a.ends.isoformat()}",
            "Your assignment expires soon",
            f"{a.get_role_display()} · Contact ICT about renewal.",
            reverse("account"),
            due=timezone.localdate(a.ends),
        )
    events = Event.objects.filter(site=a.site, at__gte=feed.now - timedelta(days=30))
    for event in events.filter(
        target=f"{a._meta.label}:{a.pk}",
        action__in=[
            "Password changed",
            "Supervised password reset",
            "Supervised reset verification failed",
        ],
    ).order_by("-at"):
        feed.add(
            f"account/{event.pk}",
            event.action,
            "Contact ICT if you did not initiate this change.",
            reverse("account"),
            at=event.at,
            urgent=True,
        )
    if a.role in INTAKE:
        intake_items(feed)
    if a.role in (R.OFFICER, R.CLIENT):
        for cert in (
            permitted_reports(a)
            .filter(
                issued__gte=feed.now - timedelta(days=30),
                withdrawal=None,
                replacement=None,
                impacts=None,
            )
            .only("id", "issued")
            .order_by("-issued")
        ):
            link = (
                reverse("portal")
                if a.role == R.CLIENT
                else reverse("reports") + "?q=" + str(cert.pk)
            )
            feed.add(
                f"certificate/{cert.pk}",
                "Certificate issued",
                "View the current report.",
                link,
                at=cert.issued,
            )
    if a.role in (R.ANALYST, R.REVIEW, R.SIGN):
        work = assigned(a).filter(receipt__disposal=None)
        if a.role == R.ANALYST:
            work = work.filter(result=None)
        action = {
            R.ANALYST: "Assigned worksheet",
            R.REVIEW: "Technical review pending",
            R.SIGN: "Release decision pending",
        }[a.role]
        for w in work.select_related("receipt__sample__case", "run").order_by(
            "receipt__sample__case__due"
        ):
            s = w.receipt.sample
            feed.add(
                f"work/{w.pk}/{w.run.held}",
                "Work on hold" if w.run.held else action,
                s.identifier,
                reverse("worksheet", args=[w.pk]),
                due=s.case.due,
                urgent=w.run.held,
            )
    elif a.role == R.QUALITY:
        for item in CorrectiveAction.objects.filter(site=a.site, closed=None).order_by(
            "due"
        ):
            feed.add(
                f"capa/{item.pk}",
                "Open corrective action",
                f"Action {item.pk}",
                reverse("resources")
                if item.owner_id == a.pk
                else reverse("close", args=[item.pk]),
                due=item.due,
            )
    elif a.role == R.ICT:
        for item in events.filter(action="Account closure review requested").order_by(
            "-at"
        ):
            feed.add(
                f"privacy/{item.pk}",
                "Account review requested",
                "Check the privacy request history.",
                reverse("account_requests"),
                at=item.at,
                urgent=True,
            )
    elif a.role == R.CLIENT:
        from intake.clients import grants

        for item in Clarification.objects.filter(
            entitlement__in=grants(a), answered=None
        ):
            feed.add(
                f"clarification/{item.pk}",
                "Clarification needed",
                "Review your submissions.",
                reverse("portal"),
                at=item.asked,
            )
    elif a.role == R.AUDIT:
        for grant in EvidenceGrant.objects.filter(
            assignment=a, case__policy__site=a.site, revoked=False, expires__gt=feed.now
        ).exclude(authority=""):
            feed.add(
                f"evidence/{grant.pk}",
                "Evidence access expires",
                "Review the granted case.",
                reverse("reconstruction", args=[grant.case_id]),
                due=timezone.localdate(grant.expires),
            )


def demo_key(a):
    return f"read_alerts_{a.pk}"


def collect(request):
    a = request.assignment
    feed = Feed(a)
    common_items(feed)
    source = getattr(settings, "NOTIFICATION_SOURCE", None)
    if source:
        import_string(source)(request, feed)
    if getattr(settings, "DEMO_ONLY", False):
        read = request.session.get(demo_key(a), [])
    else:
        read = NotificationRead.objects.filter(
            assignment=a, key__in=feed.items.keys()
        ).values_list("key", flat=True)
    for key in read:
        if key in feed.items:
            feed.items[key].unread = False
    return feed.items


def mark(request, items, keys):
    a = request.assignment
    if getattr(settings, "DEMO_ONLY", False):
        request.session[demo_key(a)] = list(
            {item.key for item in items.values() if not item.unread} | set(keys)
        )
    else:
        NotificationRead.objects.bulk_create(
            [NotificationRead(assignment=a, key=key) for key in keys],
            ignore_conflicts=True,
        )


@restricted()
@require_safe
def count(request):
    if request.GET.get("context") != str(request.assignment.pk):
        raise PermissionDenied
    return JsonResponse({"unread": sum(n.unread for n in collect(request).values())})


@restricted()
@require_http_methods(["GET", "POST"])
def inbox(request):
    a = request.assignment
    items = collect(request)
    unread = [n.key for n in items.values() if n.unread]
    snapshot = digest("".join(sorted(unread)))
    tab = request.GET.get("tab", "all")
    if tab not in ("all", "unread", "attention"):
        tab = "all"
    if request.method == "POST":
        action = request.POST.get("action")
        key = request.POST.get("key", "")
        if action == "all":
            if request.POST.get("snapshot") == snapshot:
                mark(request, items, unread)
                messages.success(request, "All notifications marked as read.")
            else:
                messages.info(
                    request, "The inbox changed. Review the latest notifications."
                )
        elif action in ("read", "open"):
            if key not in items:
                messages.info(request, "This notification is no longer available.")
            else:
                mark(request, items, [key])
                if action == "open":
                    return redirect(items[key].url)
        else:
            raise PermissionDenied
        return redirect(reverse("notifications") + "?tab=" + tab)
    rows = sorted(
        (
            n
            for n in items.values()
            if tab == "all"
            or (tab == "unread" and n.unread)
            or (tab == "attention" and n.priority <= 1)
        ),
        key=lambda n: (not n.unread, n.priority),
    )
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    record(a, a, "Notifications viewed", keys=[n.key for n in page])
    return render(
        request,
        "notifications.html",
        {"page": page, "tab": tab, "unread": len(unread), "snapshot": snapshot},
    )
