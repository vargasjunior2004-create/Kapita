# Modelo de datos conceptual — Fase 1

> Modelo conceptual para guiar la implementación. No es esquema SQL final. Montos en BOB `NUMERIC(14,2)`. IDs UUID. Timestamps UTC.

## 1. Diagrama entidad-relación (conceptual)

```mermaid
erDiagram
    LENDER ||--o{ USER_ACCOUNT : has
    LENDER ||--o{ BORROWER : owns
    LENDER ||--o{ LOAN : owns
    LENDER ||--o{ PAYMENT : receives
    LENDER ||--o{ AUDIT_EVENT : logs
    LENDER ||--o{ CALENDAR_EXCEPTION : configures

    USER_ACCOUNT ||--o{ USER_ROLE : has
    USER_ACCOUNT ||--o| BORROWER_PORTAL_ACCOUNT : may_link
    USER_ACCOUNT ||--o{ COLLECTOR_ASSIGNMENT : receives

    BORROWER ||--o| BORROWER_PORTAL_ACCOUNT : linked
    BORROWER ||--o{ LOAN : receives
    BORROWER ||--|| BORROWER_CREDIT_BALANCE : has
    BORROWER_CREDIT_BALANCE ||--o{ BORROWER_CREDIT_TRANSACTION : records

    LOAN ||--|| LOAN_ORIGINAL_TERMS : snapshots
    LOAN ||--o{ LOAN_SCHEDULE_VERSION : versions
    LOAN_SCHEDULE_VERSION ||--o{ INSTALLMENT : contains
    LOAN ||--o{ COLLECTOR_ASSIGNMENT : assigns
    LOAN ||--o{ PAYMENT : receives
    LOAN ||--o{ CONDONATION : records

    INSTALLMENT ||--o{ PAYMENT_ALLOCATION : receives
    INSTALLMENT ||--o{ CONDONATION : affected

    PAYMENT ||--o{ PAYMENT_ALLOCATION : creates
    PAYMENT ||--o{ PAYMENT_EXCESS_RESOLUTION : may_have
    PAYMENT ||--o{ PAYMENT_REVERSAL : may_have
    PAYMENT_ALLOCATION ||--o{ REVERSAL_ALLOCATION : reversed_by

    USER_ACCOUNT ||--o{ PAYMENT : registers
    USER_ACCOUNT ||--o{ PAYMENT_REVERSAL : requests_authorizes
    USER_ACCOUNT ||--o{ CONDONATION : requests_authorizes
    USER_ACCOUNT ||--o{ AUDIT_EVENT : acts
```

## 2. Entidades principales

### 2.1 Lender
- `id`, `name`, `slug`, `status`, `created_at`, `updated_at`.
- Tenant de aislamiento.
- `slug` identifica el tenant en el login de sus usuarios.

### 2.2 UserAccount
- `id`, `lender_id` nullable para admin plataforma, `email`, `full_name`, `password_hash`, `token_version`, `status`, `last_login_at`, timestamps.
- Hash Argon2id/equivalente.
- `token_version` invalida access tokens tras cambio/reset de contraseña.

### 2.3 Role / UserRole
- Roles: `PLATFORM_ADMIN`, `LENDER_OWNER`, `COLLECTOR`, `BORROWER`.
- Contexto de organización y permisos.

### 2.3.1 AuthSession (Fase 4)
- Sesión de refresh token asociada a un usuario.
- Almacena solo hash del token, expiración, revocación y metadatos de acceso.
- Implementada en `auth_sessions`.

### 2.4 Borrower
- `id`, `lender_id`, `full_name`, `document_number`, `phone`, `email`, `address`, `status`, timestamps.
- `document_number` es único por `lender_id` (normalizado a mayúsculas).
- Sin borrado físico: la desactivación usa `status = INACTIVE`.

### 2.5 BorrowerPortalAccount
- Vínculo `borrower_id` - `user_account_id`.
- Acceso solo a recursos propios.
- Un prestatario tiene como máximo una cuenta portal.
- La cuenta reutiliza `user_accounts` con rol `BORROWER` y login por `lender_slug`.

### 2.6 Loan
- `id`, `lender_id`, `borrower_id`, `created_by_user_id`.
- `principal_amount`, `total_rate_percent`, `interest_total`, `total_payable` NUMERIC(14,2).
- `term_count`.
- `frequency_type`, `frequency_config` JSONB.
- `start_date`, `disbursement_date`.
- `status`: `ACTIVO`, `ATRASADO`, `CERRADO`, `CANCELADO`.
- `current_schedule_version_id`.
- `formalized_at`, timestamps.
- Fase 6 formaliza el préstamo al crearlo y genera la versión 1 del cronograma.
- La cuota `n` vence `n` intervalos después de `start_date`.

### 2.7 LoanOriginalTerms
- `id`, `loan_id`, `snapshot_json`, `version`, `created_at`.
- Inmutable al formalizar.
- Snapshot de Fase 6: motor `FLAT_TOTAL_TERM`, capital, tasa total, interés, total, plazo, frecuencia, fechas, fecha de formalización y referencia a la versión del cronograma.

### 2.8 LoanScheduleVersion (P-08-S1)
- `id`, `loan_id`, `version_number`, `status` (`VIGENTE`, `HISTORICO`).
- `frequency_type`, `frequency_config`, `reason`, `authorized_by_user_id`, `created_at`.
- Conserva cronogramas anteriores.
- Un cambio de frecuencia marca la versión vigente como `HISTORICO` y crea una nueva `VIGENTE`.

### 2.9 Installment
- `id`, `loan_id`, `schedule_version_id`, `lender_id`, `installment_number`.
- `scheduled_due_date` (contractual/original).
- `adjusted_due_date`, `adjustment_reason` (P-05).
- `principal_scheduled`, `interest_scheduled`, `total_scheduled`.
- `principal_paid`, `interest_paid`.
- `principal_condoned`, `interest_condoned`.
- `principal_balance`, `interest_balance`, `total_balance`.
- `status`: `PENDIENTE`, `PARCIAL`, `PAGADA`, `VENCIDA`, `LIQUIDADA_POR_CONDONACION`.
- Fase 6 crea las cuotas en `PENDIENTE`; los estados de pago/vencimiento se actualizan en fases 7 y 8.

### 2.10 CollectorAssignment
- `id`, `lender_id`, `loan_id`, `collector_user_id`, `assigned_by_user_id`, `status`, `assigned_at`, `unassigned_at`.

### 2.11 Payment
- `id`, `lender_id`, `loan_id`, `borrower_id`, `registered_by_user_id`.
- `amount_received` NUMERIC(14,2) — inmutable.
- `payment_method`, `received_at`, `status`, `notes`, timestamps.

### 2.12 PaymentAllocation
- `id`, `payment_id`, `installment_id`, `lender_id`.
- `amount_total`, `principal_amount`, `interest_amount`.
- `status` (`VIGENTE`, `REVERTIDA_PARCIAL`, `REVERTIDA_TOTAL`).
- `created_at`.

### 2.13 PaymentExcessResolution (P-02-S1)
- `id`, `payment_id`, `lender_id`.
- `excess_amount`.
- `resolution_type`: `APPLY_TO_NEXT_INSTALLMENTS` | `KEEP_AS_CREDIT_BALANCE`.
- `confirmed_by_user_id`, `confirmation_source` (instrucción expresa prestatario / prestamista).
- `confirmed_at`, `notes`.

### 2.14 BorrowerCreditBalance (P-02-S2)
- `id`, `lender_id`, `borrower_id`, `currency` (BOB).
- `available_balance` (derivado/cache consistente con movimientos).
- Timestamps.

### 2.15 BorrowerCreditTransaction (P-02-S2)
- `id`, `credit_balance_id`, `lender_id`.
- `type` (`CREDIT_FROM_EXCESS`, `APPLY_TO_INSTALLMENT`, `ADJUSTMENT` futuro aprobado).
- `amount`.
- `payment_id` referencia original.
- `installment_id` / `allocation_id` cuando aplica.
- `responsible_user_id`, `occurred_at`, `reason`.

### 2.16 PaymentReversal (P-04)
- `id`, `lender_id`, `payment_id`.
- `requested_by_user_id`, `authorized_by_user_id`.
- `amount_reversed`, `reason`, `status` (`SOLICITADA`, `APROBADA`, `RECHAZADA`, `APLICADA`).
- `requested_at`, `authorized_at`, `applied_at`.

### 2.17 ReversalAllocation (P-04-S1)
- `id`, `reversal_id`, `payment_allocation_id`.
- `amount_total_reversed`, `principal_reversed`, `interest_reversed`.
- Movimiento inverso vinculado a allocation original.

### 2.18 Condonation (P-03)
- `id`, `lender_id`, `loan_id`, `installment_id`.
- `requested_by_user_id`, `authorized_by_user_id`.
- `principal_amount`, `interest_amount`, `total_amount`.
- `reason`, `status`, `created_at`.

### 2.19 CalendarException (P-05-S1)
- `id`, `lender_id` nullable si nacional/global aprobado, o por lender.
- `date`, `description`, `type` (nacional/departamental/local/excepcional).
- `scope`, `action` (inhabilitar/habilitar).
- `created_by_user_id`, timestamps.
- Por defecto todos los días están habilitados; una excepción `INHABILITAR` deshabilita la fecha y `HABILITAR` la vuelve a habilitar.
- La regla del prestamista prevalece sobre la global; cambiar el calendario no modifica cronogramas ya formalizados.

### 2.20 AuditEvent
- `id`, `lender_id`, `actor_user_id`, `actor_role`, `action`.
- `entity_type`, `entity_id`.
- `before`, `after` JSONB.
- `reason`, `created_at`.
- Append-only.

## 3. Invariantes

- Ningún monto monetario usa `FLOAT`.
- `sum(installments.total_scheduled) == loan.total_payable` para versión vigente.
- `sum(installments.principal_scheduled) == loan.principal_amount` y `sum(installments.interest_scheduled) == loan.interest_total` para versión vigente.
- `total_rate_percent` representa el porcentaje total del préstamo; el interés se calcula una sola vez sobre el capital.
- Por cuota: `principal_paid + principal_condoned + principal_balance == principal_scheduled`; idem interés.
- `sum(allocations vigentes) <= payment.amount_received`.
- `sum(reversal_allocations) <= allocation vigente` y total revertido no excede disponible.
- Saldo a favor disponible = suma movimientos de crédito - suma consumos vigentes.
- No saldos negativos.
- No borrar físicamente pagos, allocations originales, reversiones, condonaciones, movimientos de saldo a favor, audit events.

## 4. Índices recomendados

- `user_account(lender_id, email)`.
- `loan(lender_id, borrower_id, status)`.
- `installment(loan_id, schedule_version_id, installment_number)`.
- `installment(lender_id, adjusted_due_date, status)`.
- `payment(lender_id, loan_id, received_at)`.
- `payment_allocation(payment_id)`, `payment_allocation(installment_id, status)`.
- `borrower_credit_transaction(credit_balance_id, occurred_at)`.
- `collector_assignment(collector_user_id, status)`.
- `audit_event(lender_id, created_at)`.