"""One canonical staff login identifier. Account provisioning remains an ICT duty."""

import re

from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def afa_email(value):
    value = value.strip()
    if len(value) > 150 or not re.fullmatch(
        r"[A-Za-z0-9._+%'-]{1,64}@afa\.go\.ke", value, re.ASCII | re.IGNORECASE
    ):
        raise ValidationError("Use your assigned @afa.go.ke email address.")
    validate_email(value)
    return value.lower()
