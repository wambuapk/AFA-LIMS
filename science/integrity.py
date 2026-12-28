"""Verify a submitted result against its protected submission event."""

import hashlib
import json
from datetime import UTC

from staff.access import BlockedOperation
from staff.models import Event

SUBMITTED = "Submitted for review"
ISSUED = "Certificate issued"
BLOCKED = "Result change blocked"
FAILED = "Result integrity check failed"
ALERTS = (BLOCKED, FAILED, "Worksheet submission denied")
# Version one is fixed. Add another version if the result schema changes.
FIELDS = {
    "value": "Result",
    "unit": "Unit",
    "qualifier": "Qualifier",
    "observation": "Observations",
    "calculation_version": "Calculation version",
    "started": "Work started",
    "finished": "Work completed",
    "deviation": "Deviation",
    "conditions": "Conditions and traceability",
    "uncertainty": "Measurement uncertainty",
    "conformity": "Reporting basis",
    "specification": "Specification",
    "decision_rule": "Decision rule",
    "statement": "Conformity statement",
    "digest": "Original evidence SHA-256",
}


def fingerprint(result):
    """Bind the technical fields, evidence, author and work to one submission."""
    values = {name: getattr(result, name) for name in FIELDS}
    values.update(
        id=result.pk,
        work=result.work_id,
        author=result.author_id,
        submitted=result.submitted,
        file=result.raw.name,
    )
    for name in ("submitted", "started", "finished"):
        if values[name]:
            values[name] = values[name].astimezone(UTC).isoformat()
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def original(obj, action, assignment_id):
    entry = (
        Event.objects.filter(
            target=f"{obj._meta.label}:{obj.pk}",
            action=action,
            assignment_id=assignment_id,
        )
        .order_by("pk")
        .first()
    )
    if not entry or entry.evidence.get("sha256") != obj.digest:
        raise BlockedOperation(
            obj, FAILED, "Original audit reference missing or inconsistent"
        )
    return entry.evidence


def verify_record(result):
    evidence = original(result, SUBMITTED, result.author_id)
    if "result_v1" not in evidence:
        return False  # Older submissions have only the original file digest.
    if evidence["result_v1"] != fingerprint(result):
        raise BlockedOperation(
            result, FAILED, "Submitted fields differ from the original record"
        )
    return True


def verify_result(result, *, download=False):
    sealed = verify_record(result)
    try:
        with result.raw.open("rb") as source:
            content = source.read() if download else None
            digest = (
                hashlib.sha256(content)
                if download
                else hashlib.file_digest(source, "sha256")
            )
    except (OSError, ValueError) as error:
        raise BlockedOperation(
            result, FAILED, "Original evidence unavailable"
        ) from error
    if digest.hexdigest() != result.digest:
        raise BlockedOperation(result, FAILED, "Original evidence checksum mismatch")
    return content if download else sealed


def verify_certificate(cert):
    original(cert, ISSUED, cert.signer_id)
    if hashlib.sha256(cert.pdf).hexdigest() != cert.digest:
        raise BlockedOperation(cert, FAILED, "Issued PDF checksum mismatch")
