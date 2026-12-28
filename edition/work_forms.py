"""Field definitions shared between practice steps and unsigned working copies."""

from django import forms
from django.utils import timezone

from intake.forms import DecisionForm, SamplingForm
from science.quality import TechnicalEvidence
from science.views import CheckForm, ReviewForm
from staff.date_widgets import EventTimeInput


class Collection(SamplingForm):
    service = forms.CharField(label="Test type", max_length=160)


class Receipt(forms.Form):
    identifier = forms.CharField(label="Observed sample ID", max_length=80)
    seal = forms.CharField(label="Observed seal", max_length=80)
    quantity = forms.DecimalField(
        label="Quantity received", max_digits=15, decimal_places=5, min_value=0
    )
    clean_quantity = SamplingForm.clean_quantity
    unit = forms.CharField(label="Quantity unit", max_length=24)
    condition = forms.CharField(label="Condition at arrival", max_length=160)
    location = forms.CharField(label="Storage location", max_length=120)


class Allocation(forms.Form):
    analyst = forms.CharField(label="Analyst reference", max_length=80)
    method = forms.CharField(label="Method code and version", max_length=120)
    equipment = forms.CharField(label="Equipment ID", max_length=120)
    calibration = forms.CharField(label="Calibration record reference", max_length=120)
    material = forms.CharField(label="Material and lot reference", max_length=120)
    reason = forms.CharField(label="Assignment or repeat reason", max_length=240)


class Analysis(TechnicalEvidence):
    started = forms.DateTimeField(
        label="Work started · EAT",
        widget=EventTimeInput(),
    )
    finished = forms.DateTimeField(
        label="Work completed · EAT",
        widget=EventTimeInput(),
    )
    observation = forms.CharField(
        label="Observations", widget=forms.Textarea(attrs={"rows": 3}), max_length=1000
    )
    evidence = forms.CharField(
        label="Evidence reference",
        max_length=140,
        help_text="Use an approved, de-identified reference. No uploads in practice.",
    )
    value = forms.CharField(label="Result", max_length=120)
    unit = forms.CharField(label="Result unit", max_length=40)
    qualifier = forms.CharField(label="Qualifier", max_length=40)
    calculation_version = forms.CharField(label="Calculation version", max_length=120)
    deviation = forms.CharField(
        label="Exception reference, if applicable", required=False, max_length=180
    )
    identifiers_checked = forms.BooleanField(
        label="Sample, test, equipment, method and lot match the assignment"
    )

    def clean(self):
        d = super().clean()
        start, end = d.get("started"), d.get("finished")
        if start and start > timezone.now():
            self.add_error("started", "Work cannot start in the future.")
        if end and (end > timezone.now() or (start and end < start)):
            self.add_error("finished", "Completion must be between the start and now.")
        return d


class Release(forms.Form):
    reference = forms.CharField(label="Release reference", max_length=100)
    reason = forms.CharField(label="Release decision and reason", max_length=360)
    confirm = forms.BooleanField(
        label="I understand that this preview has no official standing."
    )


class DisposalForm(forms.Form):
    disposed = forms.DateTimeField(
        label="Disposal date and time · EAT", widget=EventTimeInput()
    )
    officer = forms.CharField(label="Waste officer reference", max_length=100)
    reference = forms.CharField(
        label="Disposal record or manifest reference", max_length=160
    )
    complete = forms.BooleanField(
        label="Testing, repeats and all required retention periods are complete."
    )
    clear = forms.BooleanField(
        label="No active hold, complaint or investigation applies."
    )
    confirmed = forms.BooleanField(label="The waste officer has confirmed disposal.")

    def clean_disposed(self):
        value = self.cleaned_data["disposed"]
        if value > timezone.now():
            raise forms.ValidationError("Disposal cannot be in the future.")
        return value


# Multiple authorised records belong to the same numbered stage.
PHASES = (
    ("Sampling", ("sampling",)),
    ("Receipt", ("receipt",)),
    ("Acceptance", ("decision",)),
    ("Analysis", ("assign", "qc", "analysis")),
    ("Review", ("review",)),
    ("Release", ("publish",)),
    ("Sample disposal", ("disposal",)),
)

STEPS = {
    "sampling": (
        "Sampling",
        "Sampling officer",
        Collection,
        "Save sampling and continue to receipt",
    ),
    "receipt": ("Physical receipt", "Reception", Receipt, "Record receipt"),
    "decision": ("Acceptance decision", "Supervisor", DecisionForm, "Save decision"),
    "assign": ("Assign test", "Supervisor", Allocation, "Assign worksheet"),
    "qc": ("Quality check", "Quality officer", CheckForm, "Record quality check"),
    "analysis": ("Record result", "Analyst", Analysis, "Submit for review"),
    "review": ("Technical review", "Technical reviewer", ReviewForm, "Record review"),
    "publish": ("Publish result", "Signatory", Release, "Publish demo result"),
    "disposal": (
        "Sample disposal",
        "Supervisor and waste officer",
        DisposalForm,
        "Record disposal",
    ),
}
