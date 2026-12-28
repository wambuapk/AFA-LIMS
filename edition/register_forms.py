"""Administrative master records and immutable equipment and quantity logs."""

from decimal import Decimal

from django import forms
from django.utils import timezone

from science.models import Equipment, EquipmentEntry, Movement, Resource, StockLot
from science.operations import quarantine
from science.registers import RegisterReference
from staff.models import record

from .register_sources import REFERENCE_TYPES


class Dates(forms.ModelForm):
    def __init__(self, assignment, *args, **kwargs):
        self.assignment = assignment
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field, forms.DateTimeField):
                field.widget = forms.DateTimeInput(
                    attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
                )
            elif isinstance(field, forms.DateField):
                field.widget = forms.DateInput(
                    attrs={"type": "date"}, format="%Y-%m-%d"
                )

                if name in {"date", "report_date"}:
                    field.widget.attrs["max"] = timezone.localdate().isoformat()

    def clean_date(self):
        day = self.cleaned_data["date"]
        if day > timezone.localdate():
            raise forms.ValidationError("A completed record cannot be future-dated.")
        return day


class Master(Dates):
    code = forms.CharField(max_length=120)
    version = forms.CharField(max_length=80)
    evidence = forms.CharField(label="Supporting document reference", max_length=240)
    valid_from = forms.DateTimeField(label="Valid from · EAT")
    until = forms.DateTimeField(label="Valid until · EAT")
    field_order = ("code", "version", "name", "category")

    def __init__(self, *args, existing=None, **kwargs):
        self.existing = existing
        super().__init__(*args, **kwargs)
        if existing:
            for name in ("code", "version", "valid_from", "until", "evidence"):
                self.fields[name].disabled = True
                self.initial[name] = getattr(existing, name)

    def clean(self):
        d = super().clean()
        if self.existing:
            return d
        if d.get("valid_from") and d.get("until") and d["until"] <= d["valid_from"]:
            self.add_error("until", "End must follow the start.")
        if d.get("code") and d.get("version"):
            existing = Resource.objects.filter(
                site=self.assignment.site, kind=self.kind, code__iexact=d["code"]
            )
            if existing.filter(version__iexact=d["version"]).exists():
                self.add_error(
                    "version",
                    "This code and version or lot already exist at this site.",
                )
        return d

    def store(self):
        item = self.save(commit=False)
        item.resource = self.existing or Resource.objects.create(
            site=self.assignment.site,
            kind=self.kind,
            **{
                k: self.cleaned_data[k]
                for k in ("code", "version", "valid_from", "until", "evidence")
            },
        )
        item.save()
        record(
            self.assignment,
            item.resource,
            "Resource profile completed"
            if self.existing
            else "Resource registered pending approval",
            master=item.pk,
        )
        return item


class EquipmentForm(Master):
    kind = "instrument"
    code = forms.CharField(label="Equipment ID", max_length=120)
    version = forms.CharField(label="Register revision", max_length=80)

    class Meta:
        model = Equipment
        exclude = ("resource",)


class LotForm(Master):
    kind = "lot"
    code = forms.CharField(label="Item code", max_length=120)
    version = forms.CharField(label="Lot or batch number", max_length=80)
    until = forms.DateTimeField(label="Expiry or retest deadline · EAT")

    class Meta:
        model = StockLot
        exclude = ("resource",)


class EquipmentLogForm(Dates):
    malfunction = forms.TypedChoiceField(
        label="Malfunction reported?",
        choices=(("", "Select"), ("yes", "Yes"), ("no", "No")),
        coerce=lambda v: v == "yes",
    )

    class Meta:
        model = EquipmentEntry
        exclude = ("recorded_by",)

    def __init__(self, assignment, *args, **kwargs):
        super().__init__(assignment, *args, **kwargs)
        self.fields["equipment"].queryset = (
            Equipment.objects.filter(
                resource__site=assignment.site, resource__kind="instrument"
            )
            .select_related("resource")
            .order_by("resource__code")
        )

    def clean(self):
        d = super().clean()
        if d.get("report_date") and d["report_date"] > timezone.localdate():
            self.add_error("report_date", "Report date cannot be in the future.")
        if d.get("date") and d.get("report_date") and d["date"] > d["report_date"]:
            self.add_error(
                "report_date", "Report date must be on or after the work date."
            )
        if d.get("kind") in ("maintenance", "calibration") and not d.get("next_due"):
            self.add_error("next_due", "Enter the next due date.")
        if d.get("next_due") and d.get("date") and d["next_due"] <= d["date"]:
            self.add_error("next_due", "Next date must follow the work date.")
        if d.get("kind") == "calibration" and not d.get("control_range"):
            self.add_error(
                "control_range", "Include the control range from the certificate."
            )
        if (
            d.get("malfunction")
            or d.get("kind") == "fault"
            or d.get("outcome") in ("fail", "pending")
        ) and not d.get("action"):
            self.add_error("action", "An action reference is required for a hold.")
        return d

    def store(self):
        entry = self.save(commit=False)
        entry.recorded_by = self.assignment
        entry.save()
        record(
            self.assignment,
            entry,
            "Equipment log recorded",
            resource=entry.equipment.resource_id,
        )
        if entry.requires_hold:
            quarantine(self.assignment, entry.equipment.resource_id, entry.action)
        return entry


class MovementForm(Dates):
    quantity = forms.DecimalField(
        max_digits=16,
        decimal_places=4,
        min_value=Decimal("0.0001"),
        required=False,
        help_text="Use the lot’s stock unit. Leave blank only for first opening.",
    )
    field_order = ("lot", "date", "kind", "quantity")

    class Meta:
        model = Movement
        exclude = ("recorded_by", "change")

    def __init__(self, assignment, *args, **kwargs):
        super().__init__(assignment, *args, **kwargs)
        lots = (
            StockLot.objects.filter(
                resource__site=assignment.site, resource__kind="lot"
            )
            .select_related("resource")
            .order_by("name")
        )
        if self.is_bound:
            lots = lots.select_for_update(of=("self", "resource"))
        self.fields["lot"].queryset = lots

    def clean(self):
        d = super().clean()
        lot, kind, qty = d.get("lot"), d.get("kind"), d.get("quantity")
        if not lot or not kind:
            return d
        latest = lot.movements.first()
        if latest and d.get("date") and d["date"] < latest.date:
            self.add_error(
                "date", "Record a current correction instead of backdating the ledger."
            )
        if kind == "open":
            if qty is not None or lot.balance <= 0:
                self.add_error(
                    "quantity",
                    "Opening requires positive stock and no quantity change.",
                )
            if lot.movements.filter(kind="open").exists():
                self.add_error("kind", "First opening is already recorded.")
            self.instance.change = 0
        elif qty is None:
            self.add_error("quantity", "Enter a positive quantity.")
        else:
            self.instance.change = qty if kind in ("receipt", "increase") else -qty
            if lot.balance + self.instance.change < 0:
                self.add_error("quantity", "This would take the lot below zero.")
        if kind in ("open", "use"):
            now = timezone.now()
            r = lot.resource
            if (
                r.status != "current"
                or not r.evidence.strip()
                or not r.valid_from <= now < r.until
                or (d.get("date") and d["date"] < timezone.localdate(r.valid_from))
            ):
                self.add_error(
                    "lot", "Only a released, valid lot may be opened or issued."
                )
        return d

    def store(self):
        movement = self.save(commit=False)
        movement.recorded_by = self.assignment
        movement.save()
        record(
            self.assignment, movement, "Stock movement recorded", lot=movement.lot_id
        )
        return movement


class ReferenceForm(Dates):
    source = forms.ChoiceField(
        label="Form or register", choices=[("", "Select a register"), *REFERENCE_TYPES]
    )

    class Meta:
        model = RegisterReference
        exclude = ("recorded_by", "site")

    def clean(self):
        d = super().clean()
        if d.get("review_due") and d.get("date") and d["review_due"] < d["date"]:
            self.add_error("review_due", "Review cannot precede the record date.")
        return d

    def store(self):
        item = self.save(commit=False)
        item.site = self.assignment.site
        item.recorded_by = self.assignment
        item.save()
        record(self.assignment, item, "Controlled record indexed", source=item.source)
        return item
