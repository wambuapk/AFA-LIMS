"""Unsigned working copies. Catalogue choices never include live asset or staff data."""

from copy import deepcopy

from django import forms
from django.forms.utils import pretty_name
from django.utils import timezone

from staff.date_widgets import EventTimeInput

from .register_forms import (
    EquipmentForm,
    EquipmentLogForm,
    LotForm,
    MovementForm,
    ReferenceForm,
)
from .register_sources import SOURCES, source_key
from .work_forms import STEPS

ALIASES = {
    "SOP-028-equipment": "equipment",
    "SOP-028-calibration": "calibration",
    "SOP-009": "samples",
    "F-20": "documents",
}
REGISTER_FORMS = {
    "equipment": EquipmentForm,
    "calibration": EquipmentLogForm,
    "stock": LotForm,
    "movements": MovementForm,
    "references": ReferenceForm,
}
TITLES = {
    ALIASES.get(source_key(c, t), c): f"FSL-{c} · {name}" for c, name, _, t in SOURCES
}
TITLES.update(
    stock="Reagents and stock",
    movements="Stock movements",
    references="Controlled record index",
)
TITLES.update({"work-" + k: v[0] for k, v in STEPS.items()})

# The controlled original retains approvals, personal information and technical details.
COLUMNS = {
    "work-disposal": "Laboratory ID|Sample type or matrix|Test type|@Result released|Approved retention days|Approval reference|Retention ends (EAT)|Testing and repeats complete?|Holds, complaints and investigations cleared?|@Disposal time|Waste officer reference|Disposal record or manifest reference",
    "samples": "Laboratory ID|Field sample ID|Customer reference|Matrix or product|Lot or batch|Test types|@Collected|@Received|Received by (reference)|Seal and condition|Quantity and unit|Acceptance decision|Storage location|Decision reason",
    "F-02": "Sample ID|Customer reference|#Received|Test type|Issue identified|Acceptance criterion reference|Impact assessment|Decision|Notification reference|Agreed action|Authorisation reference",
    "F-03": "Sample ID|Collection site|Matrix|Lot or batch|Plan reference|@Collected|Sampler reference|Seal number|@Transferred|From (reference)|To (reference)|Condition at receipt|Custody record reference",
    "F-04": "Sample ID|Method version|Equipment ID|@Recorded|Analyst reference|Preparation worksheet reference|Deviation reference",
    "F-05": "Sample ID|Method version|#Record date|Analyst reference|Worksheet reference|QC record reference|Review reference",
    "F-06": "Sample ID|Method version|Analyte|Material lot|Equipment ID|#Record date|Reading record reference|Calibration and QC reference|Result and unit|Analyst reference|Review reference",
    "F-07": "Batch reference|#Record date|Material lot reference|Preparation record reference|QC record reference|Release record reference",
    "F-08": "Item name|Grade|Supplier and lot|#Preparation date|+Expiry or retest date|Storage reference|Preparation record reference|Verification reference",
    "SOP-029": "Workstation|@Recorded|Equipment ID|Required range and unit|Observed value and unit|Minimum and maximum|In range?|Staff reference|Action reference|Review reference",
    "F-11": "@Recorded|Equipment ID|Cycle record reference|Load reference|Operator reference|Review reference|Action reference",
    "SOP-004": "Workstation or section|Period covered|@Completed|Area or equipment ID|Cleaning record reference|Completed by (reference)|Verification reference|Corrective action reference",
    "F-13": "Method or analyte|Control chart reference|#Record date|Run ID|QC record reference|Decision|Follow-up reference|Reviewer reference",
    "F-14": "Nonconformity ID|#Identified|Source|Finding|Containment reference|Impact assessment|Cause|Corrective action|Owner reference|+Due date|Effectiveness evidence|Closure reference",
    "F-15": "Incident reference only|#Record date|Restricted file reference|Review reference|+Review due",
    "SOP-001": "Staff reference|Role|Task reference|Trainer reference|#Training date|#Assessment date|Assessor reference|Evidence reference|Outcome|Scope reference|+Reassessment due",
    "F-17": "Provider or scheme|Test and matrix|PT ID|#Received|+Submission deadline|Submission reference|Performance assessment reference|Action reference|Review reference",
    "F-18": "#Record date|Waste category|Quantity and unit|Container ID|Manifest reference|Disposal record reference|Responsible officer reference|Review reference",
    "F-19": "Report ID|Sample ID|Method version|Raw data checked?|Calculations checked?|QC passed?|Units and limits checked?|Decision rule applied?|Deviations documented?|Follow-up reference|Review decision|Reviewer reference|#Review date",
    "documents": "Document ID|Title|Version|+Effective date|Owner reference|Approver reference|File reference|+Review due|Obsolete copy control|Change reference",
}


def column(label):
    if label.startswith("@"):
        return forms.DateTimeField(label=label[1:] + " · EAT", widget=EventTimeInput())
    if label.startswith(("#", "+")):
        return forms.DateField(label=label[1:])
    if label.endswith("?"):
        return forms.ChoiceField(
            label=label,
            choices=[("", "Choose"), ("yes", "Yes"), ("no", "No"), ("na", "N/A")],
        )
    return forms.CharField(label=label, max_length=240)


class WorkingCopy(forms.Form):
    def __init__(self, key, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if key in COLUMNS:
            for i, label in enumerate(COLUMNS[key].split("|")):
                self.fields[("plan" if label.startswith("+") else "item") + str(i)] = (
                    column(label)
                )
        else:
            cls = REGISTER_FORMS[key] if key in REGISTER_FORMS else STEPS[key[5:]][2]
            if key.startswith("work-") and key != "work-sampling":
                self.fields["sample_ref"] = forms.CharField(
                    label="Sample reference", max_length=100
                )
            for name, original in cls.base_fields.items():
                if name in ("confirm", "identifiers_checked", "evidence_checked"):
                    continue
                if isinstance(original, forms.ModelChoiceField):
                    field = forms.CharField(
                        label="Equipment ID"
                        if name == "equipment"
                        else "Material and lot reference",
                        max_length=120,
                    )
                else:
                    field = deepcopy(original)
                self.fields[name] = field
            if key == "calibration":
                self.fields.update(
                    brand=forms.CharField(label="Brand", max_length=100),
                    span=forms.CharField(label="Range and resolution", max_length=140),
                )
        self.historical = set()
        for name, field in self.fields.items():
            field.label = field.label or pretty_name(name)
            field.required = False
            if isinstance(field, forms.DateTimeField):
                if name in ("valid_from", "until"):
                    field.widget = forms.DateTimeInput(
                        attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
                    )
                else:
                    self.historical.add(name)
            elif isinstance(field, forms.DateField):
                attrs = {"type": "date"}
                if not name.startswith("plan") and name not in (
                    "maintenance_due",
                    "calibration_due",
                    "next_due",
                    "review_due",
                    "due",
                ):
                    self.historical.add(name)
                    attrs["max"] = timezone.localdate().isoformat()
                field.widget = forms.DateInput(attrs=attrs, format="%Y-%m-%d")
            if isinstance(field, forms.TypedChoiceField):
                self.fields[name] = forms.ChoiceField(
                    label=field.label, choices=field.choices, required=False
                )

    def clean(self):
        d = super().clean()
        for name in self.historical:
            limit = (
                timezone.now()
                if isinstance(self.fields[name], forms.DateTimeField)
                else timezone.localdate()
            )
            if d.get(name) and d[name] > limit:
                self.add_error(name, "A completed event cannot be in the future.")
        for start, end in (
            ("started", "finished"),
            ("valid_from", "until"),
            ("date", "report_date"),
        ):
            if d.get(start) and d.get(end) and d[start] > d[end]:
                self.add_error(end, "This cannot be earlier than the start.")
        if not self.errors and all(value in (None, "") for value in d.values()):
            raise forms.ValidationError("Enter at least one field before saving.")
        return d

    def values_for_storage(self):
        return {
            name: str(self.data[name]).strip()
            for name in self.fields
            if self.cleaned_data.get(name) not in (None, "")
        }
