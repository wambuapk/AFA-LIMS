"""Site schedules, authorised registers and session-only training reminders."""

from datetime import timedelta

from django.conf import settings
from django.db.models import F, Max, Q
from django.urls import reverse
from django.utils import timezone

from science.integrity import ALERTS
from science.models import Work
from staff.access import R
from staff.models import ActivityReport, Assignment, Event
from staff.reporting import SCHEDULE, due, latest

from . import disposal, insights, registers
from .work_forms import STEPS


def reports(feed):
    a = feed.assignment
    latest_reports = (
        ActivityReport.objects.filter(site=a.site)
        .order_by("kind", "-end")
        .distinct("kind")
        .only("kind", "end", "generated")
    )
    ready = {r.kind: r for r in latest_reports}
    for kind, (label, _) in SCHEDULE.items():
        end = latest(kind, feed.now)
        report = ready.get(kind)
        if not report or report.end < end:
            if a.role == R.ICT and feed.now >= due(end) + timedelta(minutes=5):
                feed.add(
                    f"missing/{kind}/{end}",
                    f"{label} report is late",
                    "Check the reporting pipeline.",
                    reverse("controls"),
                    at=due(end),
                    urgent=True,
                )
        elif a.role in insights.READERS and report.generated >= feed.now - timedelta(
            days=30
        ):
            feed.add(
                f"report/{report.pk}",
                f"{label} report ready",
                f"Period ending {report.end - timedelta(days=1):%d %b %Y}",
                reverse("archive") + f"?report={report.pk}",
                at=report.generated,
            )


def equipment_and_stock(feed):
    a = feed.assignment
    near = feed.today + timedelta(days=30)
    equipment = registers.register_rows(a, "equipment", "", "", None).exclude(
        status="retired"
    )
    for row in equipment:
        if not hasattr(row, "equipment"):
            continue
        url = reverse("equipment") + f"?resource={row.pk}"
        _, calibration, service = row.equipment.schedule
        for label, date in (("Calibration", calibration), ("Maintenance", service)):
            if date and date <= near:
                feed.add(f"{label}/{row.pk}", f"{label} due", row.code, url, due=date)
    lots = (
        registers.register_rows(a, "stock", "", "", None)
        .exclude(status="retired")
        .annotate(movement=Max("stock__movements__pk"))
        .filter(
            Q(balance__lte=F("stock__reorder"))
            | Q(until__lte=feed.now + timedelta(days=30))
        )
    )
    for row in lots:
        url = reverse("stock") + f"?resource={row.pk}"
        if row.until <= feed.now + timedelta(days=30):
            expired = row.until <= feed.now
            feed.add(
                f"expiry/{row.pk}/{expired}",
                "Stock expired" if expired else "Stock approaching expiry",
                row.code,
                url,
                due=timezone.localdate(row.until),
                urgent=expired,
            )
        if hasattr(row, "stock") and row.movement and row.balance <= row.stock.reorder:
            feed.add(
                f"low/{row.pk}/{row.movement}", "Low stock", row.code, url, urgent=True
            )


def retention(request, feed, demo):
    source = (
        disposal.practice_rows(request, "")
        if demo
        else disposal.staff_rows(feed.assignment, "", pending_only=True)
    )
    rules = disposal.policies(request, demo)
    for row in source:
        if row["done"]:
            continue
        disposal.assess(row, rules, feed.now)
        status = row["status"]
        date = timezone.localdate(row["due"]) if row["due"] else None
        if status == "Retained" and date > feed.today + timedelta(days=7):
            continue
        label = {
            "Period required": "Retention period missing",
            "Check release time": "Check release time",
            "On hold": "Sample on hold",
            "Retained": "Retention ending soon",
            "Due for review": "Disposal review due",
        }[status]
        feed.add(
            f"disposal/{row['key']}/{status}",
            label,
            f"Lab ID · {row['lab']}",
            reverse("disposal") + "?entry=" + row["key"],
            due=date if status != "On hold" else None,
            urgent=status != "Retained",
        )


def for_assignment(request, feed):
    a = feed.assignment
    demo = getattr(settings, "DEMO_ONLY", False)
    from .implementation import EDITORS, latest
    from .standards import CONTROLS

    if not demo and a.role in (*EDITORS, R.ICT, R.MANAGER):
        flags = Event.objects.filter(site=a.site, action__in=ALERTS).order_by(
            "-at", "-pk"
        )
        for event in flags.only("at", "action")[:30]:
            feed.add(
                f"integrity/{event.pk}",
                event.action,
                f"Review audit event #{event.pk}",
                reverse("audit_trail") + f"?tab=alerts&q=%23{event.pk}",
                at=event.at,
                urgent=True,
            )
    if a.role in (*EDITORS, R.ICT, R.MANAGER):
        for code, review in latest(request).items():
            if review.status == "gap" and review.due:
                feed.add(
                    f"iso/{code}/{review.version}",
                    "Quality action required",
                    CONTROLS[code][0],
                    reverse("iso_register") + "?topic=" + code,
                    due=review.due,
                    urgent=True,
                )
    if a.role in (*insights.READERS, R.ICT):
        reports(feed)
    if a.role == R.ICT:
        grants = (
            Assignment.objects.filter(
                site=a.site,
                revoked=False,
                user__is_active=True,
                starts__lte=feed.now,
                ends__gt=feed.now,
                ends__lte=feed.now + timedelta(days=30),
            )
            .exclude(role=R.CLIENT)
            .exclude(pk=a.pk)
        )
        for g in grants:
            feed.add(
                f"grant/{g.pk}/{g.ends.isoformat()}",
                "Staff access expires soon",
                g.get_role_display(),
                reverse("controls") + f"#access-{g.pk}",
                due=timezone.localdate(g.ends),
            )
    if a.role not in registers.READERS:
        return
    equipment_and_stock(feed)
    retention(request, feed, demo)
    if demo:
        for key, case in request.session.get(f"practice_{a.pk}", {}).items():
            step = case["next"]
            if step in STEPS and step != "disposal":
                feed.add(
                    f"practice/{key}/{len(case['log'])}",
                    "Practice · " + STEPS[step][0],
                    "Continue your practice sample.",
                    reverse("lab_work") + "?case=" + key,
                )
    elif a.role == R.SUPERVISOR:
        pending = Work.objects.filter(
            run__site=a.site,
            receipt__sample__case__policy__site=a.site,
            revision=None,
            receipt__disposal=None,
        ).filter(Q(result__review__approved=False) | Q(run__held=True))
        for w in pending.select_related("receipt__sample"):
            feed.add(
                f"repeat/{w.pk}",
                "Work on hold or returned for correction",
                w.receipt.sample.identifier,
                reverse("detail", args=[w.receipt.sample.case_id]),
                urgent=True,
            )
