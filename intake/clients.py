"""Verified recipient area. No anonymous case or document URLs."""

from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from science.models import Certificate
from staff.access import R, restricted
from staff.models import record

from .models import Clarification, Entitlement


def grants(a):
    return Entitlement.objects.filter(
        assignment=a,
        case__policy__site=a.site,
        case__submitted__isnull=False,
        verification__regex=r"\S",
        revoked=False,
        expires__gt=timezone.now(),
    )


@restricted(R.CLIENT)
def portal(request):
    a = request.assignment
    access = grants(a)
    docs = Certificate.objects.filter(
        result__work__receipt__sample__case__in=access.values("case_id")
    ).order_by("-issued")
    record(
        a,
        a,
        "Client portal viewed",
        entitlements=list(access.values_list("pk", flat=True)),
    )
    return render(
        request,
        "portal.html",
        dict(
            access=access,
            docs=docs,
            questions=Clarification.objects.filter(
                entitlement__in=access, answered=None
            ),
        ),
    )


@require_POST
@restricted(R.CLIENT)
def reply(request, pk):
    a = request.assignment
    item = get_object_or_404(
        Clarification.objects.select_for_update(),
        pk=pk,
        entitlement__in=grants(a),
        answered=None,
    )
    answer = request.POST.get("answer", "").strip()
    if not 0 < len(answer) <= 1200:
        return render(request, "conflict.html", status=409)
    item.answer = answer
    item.answered = timezone.now()
    item.save(update_fields=["answer", "answered"])
    record(a, item, "Clarification answered")
    return redirect("portal")
