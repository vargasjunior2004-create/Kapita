"""Shared helpers for case-insensitive list searches."""

from typing import Any

from sqlalchemy import or_
from sqlalchemy.sql import Select


def apply_text_search(
    statement: Select[Any],
    columns: tuple[Any, ...],
    query: str | None,
) -> Select[Any]:
    """Restrict a query to rows where any column contains the trimmed term."""
    term = (query or "").strip()
    if not term:
        return statement
    return statement.where(or_(*(column.icontains(term, autoescape=True) for column in columns)))
