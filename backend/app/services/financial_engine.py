"""Pure FLAT_TOTAL_TERM engine and deterministic schedule generation.

The engine is intentionally free of database and HTTP concerns so the financial
rules can be tested in isolation. Money always uses ``Decimal`` and two-decimal
quantization; the last installment absorbs the rounding difference.
"""

import calendar as calendar_module
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from app.db.models.enums import FrequencyType

MONEY_QUANTUM = Decimal("0.01")
RATE_QUANTUM = Decimal("0.0001")
MAX_MONEY_AMOUNT = Decimal("999999999999.99")
MAX_TERM_COUNT = 1000
MIN_CUSTOM_INTERVAL_DAYS = 1
MAX_CUSTOM_INTERVAL_DAYS = 365
MAX_CALENDAR_SHIFT_DAYS = 3660
ADJUSTMENT_REASON = "Vencimiento trasladado al siguiente día habilitado."


class FinancialEngineError(ValueError):
    """Raised when loan terms or schedule inputs are invalid."""


class CalendarRules(Protocol):
    """Minimal calendar contract required by the schedule builder."""

    def is_enabled(self, day: date) -> bool:
        """Return whether a calendar day can be used as a due date."""


@dataclass(frozen=True, slots=True)
class FlatTerms:
    """Result of the FLAT_TOTAL_TERM calculation."""

    principal: Decimal
    rate_percent: Decimal
    interest_total: Decimal
    total_payable: Decimal
    term_count: int
    installment_total: Decimal
    final_installment_total: Decimal


@dataclass(frozen=True, slots=True)
class ScheduledInstallment:
    """One installment produced by the pure schedule builder."""

    installment_number: int
    scheduled_due_date: date
    adjusted_due_date: date
    adjustment_reason: str | None
    principal: Decimal
    interest: Decimal
    total: Decimal


class AlwaysEnabledCalendar:
    """Fallback calendar where every day is enabled."""

    def is_enabled(self, day: date) -> bool:
        return True


def _as_decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def quantize_money(value: Decimal) -> Decimal:
    """Round a monetary amount to BOB precision using half-up rounding."""
    return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _split_rounded_cents(total_cents: int, count: int) -> tuple[int, int]:
    """Split cents into a rounded base and a final remainder.

    The first ``count - 1`` installments use the rounded base. The last one
    absorbs the difference, matching the approved canonical example. If
    rounding up would make the last installment negative for very small
    amounts, the base falls back to the floor.
    """
    if count <= 0 or total_cents < 0:
        raise FinancialEngineError("No se puede dividir un importe inválido.")

    base = (total_cents * 2 + count) // (2 * count)
    if base * (count - 1) > total_cents:
        base = total_cents // count
    final = total_cents - base * (count - 1)
    if final < 0:
        raise FinancialEngineError("El redondeo produjo una cuota final negativa.")
    return base, final


def calculate_flat_total_terms(
    principal: Decimal | int | str,
    rate_percent: Decimal | int | str,
    term_count: int,
) -> FlatTerms:
    """Calculate FLAT_TOTAL_TERM amounts for one loan.

    ``rate_percent`` is the total interest percentage of the loan, not a
    monthly or daily rate.
    """
    principal_amount = quantize_money(_as_decimal(principal))
    rate = _as_decimal(rate_percent).quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP)

    if principal_amount <= 0:
        raise FinancialEngineError("El capital debe ser mayor que cero.")
    if rate < 0:
        raise FinancialEngineError("La tasa total no puede ser negativa.")
    if term_count < 1 or term_count > MAX_TERM_COUNT:
        raise FinancialEngineError(
            f"El plazo debe estar entre 1 y {MAX_TERM_COUNT} cuotas."
        )

    interest_total = quantize_money(principal_amount * rate / Decimal("100"))
    total_payable = principal_amount + interest_total

    if total_payable > MAX_MONEY_AMOUNT:
        raise FinancialEngineError(
            "El total a devolver excede el máximo permitido por la precisión monetaria."
        )

    # Every installment must be representable in cents.
    if total_payable < Decimal(term_count) * MONEY_QUANTUM:
        raise FinancialEngineError(
            "El total a devolver es demasiado pequeño para la cantidad de cuotas."
        )

    total_cents = int(total_payable * 100)
    base_cents, final_cents = _split_rounded_cents(total_cents, term_count)

    return FlatTerms(
        principal=principal_amount,
        rate_percent=rate,
        interest_total=interest_total,
        total_payable=total_payable,
        term_count=term_count,
        installment_total=Decimal(base_cents) / 100,
        final_installment_total=Decimal(final_cents) / 100,
    )


def normalize_frequency_config(
    frequency_type: FrequencyType,
    raw_config: Mapping[str, Any] | None,
) -> dict[str, int]:
    """Validate and normalize the frequency configuration payload."""
    config = dict(raw_config or {})

    if frequency_type == FrequencyType.CUSTOM:
        if set(config) != {"interval_days"}:
            raise FinancialEngineError(
                "La frecuencia personalizada requiere únicamente 'interval_days'."
            )
        interval = config["interval_days"]
        if isinstance(interval, bool) or not isinstance(interval, int):
            raise FinancialEngineError(
                "'interval_days' debe ser un número entero de días."
            )
        if not MIN_CUSTOM_INTERVAL_DAYS <= interval <= MAX_CUSTOM_INTERVAL_DAYS:
            raise FinancialEngineError(
                "La frecuencia personalizada debe estar entre 1 y 365 días."
            )
        return {"interval_days": interval}

    if config:
        raise FinancialEngineError(
            "Solo la frecuencia personalizada admite 'interval_days'."
        )
    return {}


def _add_months(anchor: date, months: int) -> date:
    """Add months preserving the anchor day, clamped to the month end."""
    month_index = anchor.month - 1 + months
    year = anchor.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar_module.monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def _raw_due_date(
    start_date: date,
    frequency_type: FrequencyType,
    frequency_config: Mapping[str, int],
    installment_number: int,
) -> date:
    if frequency_type == FrequencyType.DAILY:
        return start_date + timedelta(days=installment_number)
    if frequency_type == FrequencyType.WEEKLY:
        return start_date + timedelta(days=7 * installment_number)
    if frequency_type == FrequencyType.BIWEEKLY:
        return start_date + timedelta(days=15 * installment_number)
    if frequency_type == FrequencyType.MONTHLY:
        return _add_months(start_date, installment_number)
    if frequency_type == FrequencyType.CUSTOM:
        interval = frequency_config.get("interval_days")
        if interval is None:
            raise FinancialEngineError(
                "La frecuencia personalizada requiere 'interval_days'."
            )
        return start_date + timedelta(days=interval * installment_number)
    raise FinancialEngineError("Frecuencia de cobro no soportada.")


def _adjust_due_date(
    scheduled_due_date: date,
    calendar_rules: CalendarRules,
) -> tuple[date, str | None]:
    adjusted = scheduled_due_date
    for _ in range(MAX_CALENDAR_SHIFT_DAYS):
        if calendar_rules.is_enabled(adjusted):
            if adjusted == scheduled_due_date:
                return adjusted, None
            return adjusted, ADJUSTMENT_REASON
        adjusted += timedelta(days=1)
    raise FinancialEngineError(
        "No se encontró un día habilitado dentro del rango del calendario."
    )


def split_installment_amounts(terms: FlatTerms) -> list[tuple[Decimal, Decimal, Decimal]]:
    """Split the total payable into principal/interest per installment.

    Interest is distributed proportionally to each installment total using
    integer cents. Residual cents are assigned from the last installment
    backwards, so the allocation is deterministic. Principal is the remainder of
    each installment. This keeps every sum exact:
    ``sum(total) == total_payable``, ``sum(interest) == interest_total`` and
    ``sum(principal) == principal``.
    """
    total_cents = int(terms.total_payable * 100)
    interest_cents = int(terms.interest_total * 100)
    if interest_cents > total_cents:
        raise FinancialEngineError("El interés no puede superar el total a devolver.")

    total_per_installment = [int(terms.installment_total * 100)] * (
        terms.term_count - 1
    ) + [int(terms.final_installment_total * 100)]

    if interest_cents == 0:
        interest_per_installment = [0] * terms.term_count
    else:
        interest_per_installment = [
            (installment_cents * interest_cents) // total_cents
            for installment_cents in total_per_installment
        ]
        residual_cents = interest_cents - sum(interest_per_installment)
        for index in range(
            terms.term_count - 1,
            terms.term_count - 1 - residual_cents,
            -1,
        ):
            interest_per_installment[index] += 1

    components: list[tuple[Decimal, Decimal, Decimal]] = []
    for total_cents_for_installment, interest_cents_for_installment in zip(
        total_per_installment,
        interest_per_installment,
        strict=True,
    ):
        principal_cents = total_cents_for_installment - interest_cents_for_installment
        if principal_cents < 0:
            raise FinancialEngineError(
                "El redondeo produjo un componente de capital negativo."
            )

        components.append(
            (
                Decimal(principal_cents) / 100,
                Decimal(interest_cents_for_installment) / 100,
                Decimal(total_cents_for_installment) / 100,
            )
        )

    return components


def build_schedule(
    terms: FlatTerms,
    frequency_type: FrequencyType,
    frequency_config: Mapping[str, int],
    start_date: date,
    calendar_rules: CalendarRules | None = None,
) -> list[ScheduledInstallment]:
    """Build the deterministic installment schedule for a formalized loan."""
    rules = calendar_rules or AlwaysEnabledCalendar()
    components = split_installment_amounts(terms)
    schedule: list[ScheduledInstallment] = []

    for number, (principal, interest, total) in enumerate(components, start=1):
        try:
            scheduled_due_date = _raw_due_date(
                start_date,
                frequency_type,
                frequency_config,
                number,
            )
        except (OverflowError, ValueError) as exc:
            raise FinancialEngineError(
                "El rango de fechas del cronograma no es válido."
            ) from exc
        adjusted_due_date, adjustment_reason = _adjust_due_date(
            scheduled_due_date,
            rules,
        )
        schedule.append(
            ScheduledInstallment(
                installment_number=number,
                scheduled_due_date=scheduled_due_date,
                adjusted_due_date=adjusted_due_date,
                adjustment_reason=adjustment_reason,
                principal=principal,
                interest=interest,
                total=total,
            )
        )

    return schedule
