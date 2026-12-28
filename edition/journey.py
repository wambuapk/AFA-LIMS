"""Combine events already authorised by the case detail view. No raw observations."""

from django import template

from science.models import Certificate

register = template.Library()


@register.filter
def chronology(sample):
    r = sample.receipt
    events = [(sample.case.submitted, "Sampling registered", sample.case.reference)]
    if sample.collected:
        events.append((sample.collected, "Sample collected", sample.collection_site))
    for movement in r.history.all():
        events.append((movement.at, movement.reason, movement.location))
    if hasattr(r, "decision"):
        events.append(
            (r.decision.at, r.decision.get_outcome_display(), r.decision.reason)
        )
    for hold in r.holds.all():
        events.append((hold.opened, "Hold opened", ""))
        if hold.released:
            events.append((hold.released, "Hold released", ""))
    # The parent view binds work to both this receipt and the active laboratory.
    for w in sample.timeline.select_related("run").prefetch_related(
        "result__review", "run__checks"
    ):
        events.append(
            (
                w.run.created,
                "Repeat assigned" if w.previous_id else "Laboratory work assigned",
                "Run on hold" if w.run.held else "",
            )
        )
        for check in w.run.checks.all():
            events.append(
                (
                    check.at,
                    "Quality check passed" if check.passed else "Quality hold recorded",
                    "",
                )
            )
        if not hasattr(w, "result"):
            continue
        events.append((w.result.submitted, "Submitted for review", ""))
        if hasattr(w.result, "review"):
            review = w.result.review
            events.append(
                (
                    review.at,
                    "Technical review approved"
                    if review.approved
                    else "Returned for correction",
                    "",
                )
            )
        c = Certificate.objects.filter(result=w.result).defer("pdf").first()
        if not c:
            continue
        impacts = list(c.impacts.all())
        if hasattr(c, "withdrawal"):
            status = "Withdrawn"
            events.append((c.withdrawal.at, "Report withdrawn", str(c.pk)))
        elif Certificate.objects.filter(previous=c).exists():
            status = "Superseded"
        elif impacts:
            status = "Under assessment"
        else:
            status = "Current"
        events.append(
            (
                c.issued,
                "Amendment issued" if c.previous_id else "Report issued",
                f"{c.pk} · {status}",
            )
        )
        for impact in impacts:
            events.append((impact.at, "Impact assessment required", str(c.pk)))
        for job in c.deliveries.all():
            events.append(
                (
                    job.queued,
                    job.get_action_display() + " queued",
                    "Delivery unconfirmed" if not job.delivered else "",
                )
            )
            if job.delivered:
                events.append(
                    (job.delivered, job.get_action_display() + " delivered", str(c.pk))
                )
    if hasattr(r, "disposal"):
        events.append((r.disposal.disposed, "Sample disposal recorded", ""))
    return sorted(events, key=lambda row: row[0])


@register.filter
def quality_topics(key):
    from .standards import review_topics

    return review_topics(key)
