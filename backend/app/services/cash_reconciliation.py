"""Reconciliation of recorded payments and independently verified physical cash."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from app.db.models.enums import ReversalStatus

ZERO = Decimal("0.00")


class PaymentMedium(StrEnum):
    CASH = "CASH"
    ELECTRONIC = "ELECTRONIC"


@dataclass(frozen=True, slots=True)
class ReconciliationReversal:
    """An accounting reversal of a payment."""

    reversal_id: UUID
    amount: Decimal
    status: ReversalStatus


@dataclass(frozen=True, slots=True)
class ReconciliationPayment:
    """A single payment and the information needed to reconcile it."""

    payment_id: UUID
    amount_received: Decimal
    payment_method: str
    reversals: tuple[ReconciliationReversal, ...] = ()
    verified_medium: PaymentMedium | None = None
    verified_cash_received: Decimal | None = None
    verified_reversal_ids: frozenset[UUID] = frozenset()


@dataclass(frozen=True, slots=True)
class ReconciliationTotals:
    cash_expected: Decimal
    cash_net_accounting: Decimal
    electronic_net_accounting: Decimal
    cash_payment_count: int


@dataclass(frozen=True, slots=True)
class CashDelivery:
    """A delivery made against one reconciliation."""

    delivery_id: UUID
    amount: Decimal


@dataclass(frozen=True, slots=True)
class DeliveryTotals:
    delivered: Decimal
    difference: Decimal


def payment_medium(method: str, verified: PaymentMedium | None) -> PaymentMedium | None:
    """Recognize only known methods; other values need an explicit classification."""
    recognized = {
        "EFECTIVO": PaymentMedium.CASH,
        "TRANSFERENCIA": PaymentMedium.ELECTRONIC,
    }.get(method.strip().upper())
    if recognized is not None and verified is not None and recognized != verified:
        raise ValueError("La clasificación contradice el método de pago registrado.")
    return recognized or verified


def reconcile_payments(payments: list[ReconciliationPayment]) -> ReconciliationTotals:
    """Calculate physical cash and net accounting amounts without double counting.

    Applied reversals alone cannot establish whether physical cash was returned. The
    verified amount refers to the original cash receipt after any physical returns,
    not to cash still held after deliveries to the lender.
    """
    cash_expected = ZERO
    cash_net = ZERO
    electronic_net = ZERO
    cash_count = 0
    seen: set[UUID] = set()

    for payment in payments:
        if payment.payment_id in seen:
            raise ValueError("Un pago no puede incluirse dos veces en un arqueo.")
        seen.add(payment.payment_id)
        if not payment.amount_received.is_finite() or payment.amount_received <= ZERO:
            raise ValueError("El importe recibido debe ser un valor positivo y finito.")
        medium = payment_medium(payment.payment_method, payment.verified_medium)
        if medium is None:
            raise ValueError("El método de pago requiere clasificación explícita.")

        applied = [
            item for item in payment.reversals if item.status == ReversalStatus.APLICADA
        ]
        if len({item.reversal_id for item in applied}) != len(applied):
            raise ValueError("Una reversión no puede incluirse dos veces.")
        if any(not item.amount.is_finite() or item.amount <= ZERO for item in applied):
            raise ValueError("Los importes revertidos deben ser positivos y finitos.")
        reversed_amount = sum((item.amount for item in applied), ZERO)
        if reversed_amount > payment.amount_received:
            raise ValueError("Las reversiones superan el importe recibido.")
        net = payment.amount_received - reversed_amount

        if medium == PaymentMedium.ELECTRONIC:
            if payment.verified_cash_received is not None:
                raise ValueError("Un pago electrónico no puede tener efectivo verificado.")
            electronic_net += net
            continue

        if not applied and (
            payment.verified_cash_received is not None or payment.verified_reversal_ids
        ):
            raise ValueError("No hay reversiones aplicadas que requieran verificación física.")
        if applied and (
            payment.verified_cash_received is None
            or payment.verified_reversal_ids != {item.reversal_id for item in applied}
        ):
            raise ValueError("La reversión en efectivo requiere verificación física.")
        physical_cash = (
            payment.verified_cash_received
            if payment.verified_cash_received is not None
            else payment.amount_received
        )
        if (
            not physical_cash.is_finite()
            or physical_cash < ZERO
            or physical_cash > payment.amount_received
        ):
            raise ValueError("El efectivo verificado está fuera del importe recibido.")
        cash_expected += physical_cash
        cash_net += net
        if physical_cash > ZERO:
            cash_count += 1

    return ReconciliationTotals(
        cash_expected=cash_expected,
        cash_net_accounting=cash_net,
        electronic_net_accounting=electronic_net,
        cash_payment_count=cash_count,
    )


def reconcile_deliveries(expected: Decimal, deliveries: list[CashDelivery]) -> DeliveryTotals:
    """Sum distinct deliveries without treating them as borrower payments."""
    if not expected.is_finite() or expected < ZERO:
        raise ValueError("El efectivo esperado debe ser un valor no negativo y finito.")
    seen: set[UUID] = set()
    delivered = ZERO
    for delivery in deliveries:
        if delivery.delivery_id in seen:
            raise ValueError("Una entrega no puede incluirse dos veces.")
        if not delivery.amount.is_finite() or delivery.amount <= ZERO:
            raise ValueError("Cada entrega debe tener un importe positivo y finito.")
        seen.add(delivery.delivery_id)
        delivered += delivery.amount
    return DeliveryTotals(delivered=delivered, difference=delivered - expected)


def validate_confirmation(totals: DeliveryTotals) -> None:
    """Require the full expected amount before confirming receipt."""
    if totals.difference < ZERO:
        raise ValueError("El faltante debe completarse antes de confirmar.")
