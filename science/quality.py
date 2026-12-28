"""Shared technical evidence fields and checks for staff and practice records."""

from django import forms
from django.utils import timezone

from .models import Result

RULE_FIELDS = ("specification", "decision_rule", "statement")
TECHNICAL_FIELDS = ("conditions", "uncertainty", "conformity", *RULE_FIELDS)


class TechnicalEvidence(forms.Form):
    conditions = forms.CharField(
        label="Environment and traceability record reference",
        max_length=180,
        help_text="Link the applicable conditions, calibration chain and reference materials.",
    )
    uncertainty = forms.CharField(
        label="Measurement uncertainty or justified exclusion",
        max_length=240,
        help_text="Use approved report wording. Include units and coverage where relevant, or explain why it does not apply.",
    )
    conformity = forms.ChoiceField(
        label="Reporting basis",
        choices=[("", "Choose"), *Result._meta.get_field("conformity").choices],
        help_text="Complete the next three fields only for a statement of conformity.",
    )
    specification = forms.CharField(
        label="Specification, version and limit", max_length=200, required=False
    )
    decision_rule = forms.CharField(
        label="Approved decision rule and authority", max_length=200, required=False
    )
    statement = forms.CharField(
        label="Authorised conformity wording", max_length=240, required=False
    )

    def clean(self):
        data = super().clean()
        for field in RULE_FIELDS:
            if data.get("conformity") == "statement" and not data.get(field):
                self.add_error(field, "Required for a statement of conformity.")
            if data.get("conformity") == "result" and data.get(field):
                self.add_error(field, "Leave blank for a result-only report.")
        return data


def complete(result):
    data = {name: getattr(result, name) for name in TECHNICAL_FIELDS}
    run = result.work.run
    # Submitted times have minute precision. Apply the same bounds at review and issue.
    return bool(
        TechnicalEvidence(data).is_valid()
        and result.started
        and result.finished
        and run.created.replace(second=0, microsecond=0)
        <= result.started
        <= result.finished
        <= result.submitted
        <= timezone.now()
        and calibration_covers(run, result.finished)
    )


def calibration_covers(run, finished):
    entry = run.calibration_at_assignment
    return bool(
        entry
        and entry.outcome == "pass"
        and not entry.malfunction
        and entry.reference.strip()
        and entry.next_due
        and entry.date
        <= timezone.localdate(run.created)
        <= timezone.localdate(finished)
        < entry.next_due
    )
