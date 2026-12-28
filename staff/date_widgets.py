"""Calendar limits for recorded events, using the laboratory's local date."""

from django import forms
from django.utils import timezone


class EventTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self):
        super().__init__(format="%Y-%m-%dT%H:%M")

    def get_context(self, name, value, attrs):
        # Keep today's picker usable when an entry form remains open for a while.
        attrs = {**(attrs or {}), "max": f"{timezone.localdate()}T23:59"}
        return super().get_context(name, value, attrs)
