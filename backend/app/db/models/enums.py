"""Domain enumerations stored as strings in PostgreSQL."""

import enum


class LenderStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class UserStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class BorrowerStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class RoleCode(enum.StrEnum):
    PLATFORM_ADMIN = "PLATFORM_ADMIN"
    LENDER_OWNER = "LENDER_OWNER"
    LENDER_VIEWER = "LENDER_VIEWER"
    COLLECTOR = "COLLECTOR"
    BORROWER = "BORROWER"


class LoanStatus(enum.StrEnum):
    ACTIVO = "ACTIVO"
    ATRASADO = "ATRASADO"
    CERRADO = "CERRADO"
    CANCELADO = "CANCELADO"


class FrequencyType(enum.StrEnum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"
    BIWEEKLY = "BIWEEKLY"
    MONTHLY = "MONTHLY"
    CUSTOM = "CUSTOM"


class ScheduleVersionStatus(enum.StrEnum):
    VIGENTE = "VIGENTE"
    HISTORICO = "HISTORICO"


class InstallmentStatus(enum.StrEnum):
    PENDIENTE = "PENDIENTE"
    PARCIAL = "PARCIAL"
    PAGADA = "PAGADA"
    VENCIDA = "VENCIDA"
    LIQUIDADA_POR_CONDONACION = "LIQUIDADA_POR_CONDONACION"


class CollectorAssignmentStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class PaymentStatus(enum.StrEnum):
    REGISTRADO = "REGISTRADO"
    REVERTIDO_PARCIAL = "REVERTIDO_PARCIAL"
    REVERTIDO_TOTAL = "REVERTIDO_TOTAL"


class AllocationStatus(enum.StrEnum):
    VIGENTE = "VIGENTE"
    REVERTIDA_PARCIAL = "REVERTIDA_PARCIAL"
    REVERTIDA_TOTAL = "REVERTIDA_TOTAL"


class ExcessResolutionType(enum.StrEnum):
    APPLY_TO_NEXT_INSTALLMENTS = "APPLY_TO_NEXT_INSTALLMENTS"
    KEEP_AS_CREDIT_BALANCE = "KEEP_AS_CREDIT_BALANCE"


class ExcessConfirmationSource(enum.StrEnum):
    BORROWER_INSTRUCTION = "BORROWER_INSTRUCTION"
    LENDER_DECISION = "LENDER_DECISION"


class CreditTransactionType(enum.StrEnum):
    CREDIT_FROM_EXCESS = "CREDIT_FROM_EXCESS"
    APPLY_TO_INSTALLMENT = "APPLY_TO_INSTALLMENT"
    RESTORE_FROM_REVERSAL = "RESTORE_FROM_REVERSAL"
    REVERSAL = "REVERSAL"
    ADJUSTMENT = "ADJUSTMENT"


class ReversalStatus(enum.StrEnum):
    SOLICITADA = "SOLICITADA"
    APROBADA = "APROBADA"
    RECHAZADA = "RECHAZADA"
    APLICADA = "APLICADA"


class CondonationStatus(enum.StrEnum):
    SOLICITADA = "SOLICITADA"
    APROBADA = "APROBADA"
    RECHAZADA = "RECHAZADA"
    APLICADA = "APLICADA"


class CalendarExceptionType(enum.StrEnum):
    NACIONAL = "NACIONAL"
    DEPARTAMENTAL = "DEPARTAMENTAL"
    LOCAL = "LOCAL"
    EXCEPCIONAL = "EXCEPCIONAL"


class CalendarExceptionScope(enum.StrEnum):
    GLOBAL = "GLOBAL"
    LENDER = "LENDER"


class CalendarExceptionAction(enum.StrEnum):
    INHABILITAR = "INHABILITAR"
    HABILITAR = "HABILITAR"
