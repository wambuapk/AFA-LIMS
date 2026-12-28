from django import forms
from django.utils import timezone

from staff.date_widgets import EventTimeInput

from .models import Case, Decision, Receipt, Sampling


class TrackingForm(forms.ModelForm):
    class Meta:
        model = Case
        fields = ["kind", "reference", "consignment", "priority", "due"]
        labels = {
            "kind": "Sample origin",
            "consignment": "Consignment (required for border samples)",
        }
        widgets = {"due": forms.DateInput(attrs={"type": "date"})}

    def clean(self):
        data = super().clean()
        if data.get("kind") == "border" and not data.get("consignment"):
            self.add_error("consignment", "Enter the border consignment.")
        if data.get("due") and data["due"] < timezone.localdate():
            self.add_error("due", "Use today or a future date.")
        return data


class SamplingForm(forms.ModelForm):
    agreement = forms.CharField(
        label="Scope and agreement review reference",
        max_length=140,
        help_text="Cite the agreed work, capability review and any applicable decision rule.",
    )
    plan = forms.CharField(
        label="Sampling plan or custody record reference", max_length=140
    )

    class Meta:
        model = Sampling
        fields = [
            "identifier",
            "collected",
            "collection_site",
            "sampler",
            "agreement",
            "plan",
            "lot",
            "commodity",
            "seal",
            "quantity",
            "unit",
            "condition",
        ]

        widgets = {"collected": EventTimeInput()}
        labels = {
            "commodity": "Commodity or matrix",
            "identifier": "Field sample ID",
            "lot": "Lot or batch",
        }

    def clean_collected(self):
        value = self.cleaned_data.get("collected")
        if value and value > timezone.now():
            raise forms.ValidationError("Collection cannot be in the future.")
        return value

    def clean_quantity(self):
        value = self.cleaned_data["quantity"]
        if value <= 0:
            raise forms.ValidationError("Enter a positive quantity.")
        return value


class ApprovedTest:
    def __init__(self, *args, policy, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"] = forms.ChoiceField(
            label="Test type",
            choices=[("", "Select a test")] + [(s, s) for s in policy.services],
            help_text="Only approved services are available.",
        )


class ExistingSampleForm(ApprovedTest, forms.Form):
    """Choose a test for an already recorded sample."""


class SampleForm(ApprovedTest, SamplingForm):
    service = forms.ChoiceField(label="Test type")


class ReceiptForm(forms.ModelForm):
    class Meta:
        model = Receipt
        fields = ["identifier", "seal", "quantity", "unit", "condition", "location"]

    def __init__(self, *args, policy, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["location"] = forms.ChoiceField(
            choices=[(s, s) for s in policy.locations]
        )
        self.fields["identifier"].widget.attrs["autofocus"] = True


class DecisionForm(forms.ModelForm):
    class Meta:
        model = Decision
        fields = ["outcome", "reason"]


class ScanForm(forms.Form):
    token = forms.UUIDField(
        label="Scan QR or type the opaque code",
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "off"}),
    )
    destination = forms.ChoiceField(required=False)
    reason = forms.CharField(required=False, max_length=200)

    def __init__(self, *args, policy, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["destination"].choices = [("", "Verify only")] + [
            (s, s) for s in policy.locations
        ]
