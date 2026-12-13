"""Shared field validators."""

import re

from app.core.config import settings

MAX_PASSWORD_LENGTH = 128

_MOBILE_SEPARATORS = re.compile(r"[\s().-]+")
_BOLIVIAN_MOBILE = re.compile(r"(?:\+591)?(\d{8})")


def validate_new_password(value: str) -> str:
    """Validate a new password against the configured policy."""
    if len(value) < settings.password_min_length:
        raise ValueError(
            f"La contraseña debe tener al menos {settings.password_min_length} caracteres."
        )
    if len(value) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"La contraseña no debe superar {MAX_PASSWORD_LENGTH} caracteres."
        )
    if value != value.strip():
        raise ValueError("La contraseña no debe comenzar ni terminar con espacios.")
    return value


def normalize_bolivian_mobile(value: str) -> str:
    """Return a Bolivian mobile number in canonical +591XXXXXXXX form."""
    cleaned = _MOBILE_SEPARATORS.sub("", value.strip())
    match = _BOLIVIAN_MOBILE.fullmatch(cleaned)
    if match is None:
        raise ValueError(
            "Ingresa un número de celular boliviano de 8 dígitos, "
            "con o sin el prefijo +591."
        )
    return f"+591{match.group(1)}"
