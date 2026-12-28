"""Internal certificate preparation. No delivery transport is registered."""

from hashlib import sha256
from io import BytesIO
from xml.sax.saxutils import escape

from django.db import transaction
from django.utils import timezone
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from staff.models import Assignment, Role, record

from .integrity import ISSUED, verify_result
from .models import Certificate, Delivery, ReportingScope, Withdrawal, Work
from .operations import authorise, require
from .quality import complete


def scopes(w):
    s = w.receipt.sample
    now = timezone.now()
    result = w.result
    if not complete(result):
        return ReportingScope.objects.none()
    return (
        ReportingScope.objects.filter(
            specification=result.specification,
            decision_rule=result.decision_rule,
            policy=s.case.policy,
            method=w.run.method,
            matrix=s.commodity,
            service=s.service,
            unit=w.result.unit,
            calculation_version=w.result.calculation_version,
            starts__lte=now,
            until__gt=now,
            suspended=False,
        )
        .exclude(approval="")
        .exclude(wording="")
    )


def pdf(cert, scope):
    result = cert.result
    w = result.work
    receipt = w.receipt
    lines = [
        f"Laboratory: {cert.signer.site.name}",
        str(cert.pk),
        timezone.localtime(cert.issued).strftime("%d %b %Y %H:%M EAT"),
        f"Laboratory ID: {receipt.lab_id}",
        f"Sample: {receipt.sample.identifier} / Lot: {receipt.sample.lot}",
        f"Received: {timezone.localtime(receipt.received):%d %b %Y %H:%M} EAT",
        f"Test completed: {timezone.localtime(result.finished):%d %b %Y %H:%M} EAT",
        scope.matrix,
        scope.service,
        w.run.method.code,
        w.run.method.version,
        receipt.decision.get_outcome_display(),
        receipt.decision.reason,
        f"{result.qualifier} {result.value} {result.unit}",
        f"Measurement uncertainty: {result.uncertainty}",
        *(
            [
                f"Specification: {result.specification}",
                f"Decision rule: {result.decision_rule}",
                f"Statement of conformity: {result.statement}",
            ]
            if result.conformity == "statement"
            else ["No statement of conformity."]
        ),
        "Results apply only to the item tested. This report does not authorise border release.",
        scope.wording,
        scope.approval,
        cert.signer.user.get_username(),
    ]
    if cert.previous_id:
        lines.extend([f"Amends {cert.previous_id}", cert.reason])
    stream = BytesIO()
    styles = getSampleStyleSheet()
    elements = [Paragraph("Certificate of analysis", styles["Title"])]
    for line in lines:
        # Fail closed if a glyph is unavailable in the default PDF font.
        require(all(c.isprintable() or c == "\n" for c in line))
        require(all(ord(c) < 127 or 160 <= ord(c) <= 255 for c in line))
        elements.extend(
            [
                Paragraph(escape(line).replace("\n", "<br/>"), styles["BodyText"]),
                Spacer(1, 8),
            ]
        )
    elements.append(Paragraph("End of report", styles["Heading3"]))

    def identify_page(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.drawString(document.leftMargin, 36, f"Certificate {cert.pk}")
        canvas.drawRightString(
            document.pagesize[0] - document.rightMargin, 36, f"Page {document.page}"
        )
        canvas.restoreState()

    SimpleDocTemplate(stream).build(
        elements, onFirstPage=identify_page, onLaterPages=identify_page
    )
    return stream.getvalue()


@transaction.atomic
def issue(a, w, reason):
    require(a.role == Role.SIGN and reason.strip())
    w = Work.objects.select_for_update().get(pk=w.pk)
    authorise(a, w)
    result = w.result
    review = result.review
    require(review.approved and not hasattr(result, "certificate"))
    require(len({result.author.user_id, review.reviewer.user_id, a.user_id}) == 3)
    require(review.reviewer.site_id == result.author.site_id == a.site_id)
    require(
        result.author_id == w.run.analyst_id and review.reviewer.role == Role.REVIEW
    )
    verify_result(result)
    approved = list(scopes(w).select_for_update())
    require(len(approved) == 1)
    scope = approved[0]
    previous = (
        Certificate.objects.select_for_update(of=("self",))
        .filter(result__work__receipt=w.receipt, replacement=None)
        .first()
    )
    if previous:
        require(w.previous_id and not previous.impacts.exists())
    cert = Certificate(result=result, signer=a, reason=reason, previous=previous)
    cert.pdf = pdf(cert, scope)
    cert.digest = sha256(cert.pdf).hexdigest()
    cert.save(force_insert=True)
    Delivery.objects.create(certificate=cert, action="amend" if previous else "issue")
    record(
        a,
        cert,
        ISSUED,
        reason,
        previous=str(previous.pk) if previous else None,
        scope=scope.pk,
        review=review.pk,
        sha256=cert.digest,
    )
    return cert


@transaction.atomic
def withdraw(a, pk, reason):
    require(
        a.role == Role.SIGN
        and reason.strip()
        and Assignment.available(a.user).filter(pk=a.pk).exists()
    )
    cert = Certificate.objects.select_for_update(of=("self",)).get(
        pk=pk, signer=a, withdrawal=None, replacement=None
    )
    Withdrawal.objects.create(certificate=cert, officer=a, reason=reason)
    Delivery.objects.create(certificate=cert, action="withdraw")
    record(a, cert, "Certificate withdrawn", reason)
