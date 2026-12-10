"""Shared field validators."""

from app.core.config import settings

MAX_PASSWORD_LENGTH = 128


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
