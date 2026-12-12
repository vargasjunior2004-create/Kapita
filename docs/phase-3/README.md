# Fase 3 — Base de datos y migraciones

## Objetivo

Implementar el modelo físico de datos con SQLAlchemy 2, migraciones Alembic, constraints, índices y seeds, sin lógica de negocio financiera.

## Estado

- **Fase:** 3 — Base de datos y migraciones
- **Estado:** Completada y validada por el propietario
- **Gate:** migraciones aplican limpio → **verificado y validado** con PostgreSQL 16 local (`upgrade`, `downgrade`, `upgrade`).

## Alcance implementado

- Modelos SQLAlchemy 2 tipados para todas las entidades del MVP.
- Migración inicial Alembic `57e56e7b29e7_initial_schema.py`.
- Constraints de integridad financiera y multi-tenant.
- Índices recomendados por el modelo conceptual.
- Enums de dominio almacenados como `VARCHAR` con check constraint (`native_enum=False`).
- Seed idempotente del catálogo de roles.
- Pruebas de metadata: tablas esperadas, ausencia de `FLOAT`, montos `NUMERIC(14,2)` e invariantes de cuotas.
- Entrypoint de backend que ejecuta `alembic upgrade head` antes de iniciar la API.

## Fuera de alcance

- Lógica de negocio (cálculos financieros, pagos, reversiones, condonaciones).
- Autenticación/RBAC real (Fase 4).
- Endpoints de dominio.
- RLS de PostgreSQL (defensa adicional futura).
- Datos demo de préstamos/pagos.

## Tablas creadas

| Tabla | Propósito |
|---|---|
| `lenders` | Tenant prestamista. |
| `user_accounts` | Cuentas de acceso; admin plataforma con `lender_id = NULL`. |
| `roles` | Catálogo global de roles. |
| `user_roles` | Asignación de rol por usuario y lender. |
| `borrowers` | Prestatarios por lender. |
| `borrower_portal_accounts` | Vínculo prestatario ↔ cuenta de portal. |
| `borrower_credit_balances` | Saldo a favor por prestatario. |
| `borrower_credit_transactions` | Movimientos inmutables de saldo a favor. |
| `loans` | Préstamo formalizado y condiciones principales. |
| `loan_original_terms` | Snapshot inmutable de condiciones al formalizar. |
| `loan_schedule_versions` | Versiones de cronograma (`VIGENTE`/`HISTORICO`). |
| `installments` | Cuotas con fechas original/ajustada, montos y estados. |
| `collector_assignments` | Asignación cobrador ↔ préstamo. |
| `payments` | Pagos inmutables. |
| `payment_allocations` | Distribución de pago por cuota y componente. |
| `payment_excess_resolutions` | Confirmación explícita de excedentes. |
| `payment_reversals` | Solicitud/autorización/aplicación de reversión. |
| `reversal_allocations` | Movimientos inversos por allocation original. |
| `condonations` | Condonaciones independientes de pagos. |
| `calendar_exceptions` | Feriados/excepciones de calendario. |
| `audit_events` | Auditoría append-only. |

## Enums principales

- `LenderStatus`, `UserStatus`, `BorrowerStatus`.
- `RoleCode`: `PLATFORM_ADMIN`, `LENDER_OWNER`, `LENDER_VIEWER`, `COLLECTOR`, `BORROWER`.
  `LENDER_VIEWER` se incorporó en la Fase 11 para la demo sintética de solo consulta.
- `LoanStatus`: `ACTIVO`, `ATRASADO`, `CERRADO`, `CANCELADO`.
- `FrequencyType`: `DAILY`, `WEEKLY`, `BIWEEKLY`, `MONTHLY`, `CUSTOM`.
- `ScheduleVersionStatus`: `VIGENTE`, `HISTORICO`.
- `InstallmentStatus`: `PENDIENTE`, `PARCIAL`, `PAGADA`, `VENCIDA`, `LIQUIDADA_POR_CONDONACION`.
- `CollectorAssignmentStatus`, `PaymentStatus`, `AllocationStatus`.
- `ExcessResolutionType`: `APPLY_TO_NEXT_INSTALLMENTS`, `KEEP_AS_CREDIT_BALANCE`.
- `CreditTransactionType`, `ReversalStatus`, `CondonationStatus`.
- `CalendarExceptionType`, `CalendarExceptionScope`, `CalendarExceptionAction`.

## Invariantes reforzadas en base de datos

- Todos los montos usan `NUMERIC(14,2)`; no existe ninguna columna `FLOAT`.
- `loans.total_payable = principal_amount + interest_total`.
- `installments.total_scheduled = principal_scheduled + interest_scheduled`.
- `installments.principal_paid + principal_condoned + principal_balance = principal_scheduled`.
- `installments.interest_paid + interest_condoned + interest_balance = interest_scheduled`.
- `installments.total_balance = principal_balance + interest_balance`.
- `payment_allocations.amount_total = principal_amount + interest_amount`.
- `reversal_allocations.amount_total_reversed = principal_reversed + interest_reversed`.
- `condonations.total_amount = principal_amount + interest_amount`.
- Montos y saldos no negativos donde corresponde.
- `borrower_credit_balances.available_balance >= 0`.

> Las invariantes que dependen de lógica transaccional (por ejemplo, que la suma de allocations no supere el pago) se validarán en servicios de dominio en fases posteriores.

## Índices destacados

- `user_accounts(lender_id, email)` + índice único parcial para admin plataforma.
- `user_roles(user_id, role_id, lender_id)` + índice único parcial para plataforma.
- `loans(lender_id, borrower_id, status)`.
- `installments(loan_id, schedule_version_id, installment_number)`.
- `installments(lender_id, adjusted_due_date, status)`.
- `payments(lender_id, loan_id, received_at)`.
- `payment_allocations(installment_id, status)`.
- `borrower_credit_transactions(credit_balance_id, occurred_at)`.
- `collector_assignments(collector_user_id, status)`.
- `audit_events(lender_id, created_at)`.

## Comandos

Desde `backend/`:

```bash
# Aplicar migraciones
alembic upgrade head

# Revertir una migración
alembic downgrade -1

# Crear nueva migración
alembic revision --autogenerate -m "descripcion"

# Seed de roles
python -m app.db.seed
```

Con Docker Compose, el backend ejecuta `alembic upgrade head` automáticamente al iniciar.

Si el puerto local `5432` está ocupado:

```bash
POSTGRES_PORT=5433 docker compose up -d db
DATABASE_URL='postgresql+psycopg://appcredito:appcredito@localhost:5433/appcredito' alembic upgrade head
```

## Decisiones técnicas

- **Enums como VARCHAR con check:** `native_enum=False` para facilitar evolución y migraciones sin `ALTER TYPE`.
- **UUID como PK:** todos los identificadores usan `UUID`.
- **Timestamps UTC:** `DateTime(timezone=True)`.
- **Multi-tenant desde el esquema:** tablas de negocio incluyen `lender_id` o relación inquebrantable.
- **Pagos inmutables:** el esquema no define borrado físico de pagos/allocations/reversiones/condonaciones/auditoría.
- **FK circular resuelta:** `loans.current_schedule_version_id` se agrega después de crear `loan_schedule_versions`.
- **Seeds mínimos:** solo catálogo de roles; la creación de cuentas queda para Fase 4.

## Validación ejecutada

- `alembic upgrade head` → OK.
- `alembic downgrade base` + `alembic upgrade head` → OK.
- `python -m app.db.seed` ejecutado dos veces → idempotente; el catálogo inicial de
  cuatro roles se amplió en la Fase 11 con `LENDER_VIEWER`.
- `pytest` → 5 pruebas aprobadas.
- `ruff check .` → OK.
- `mypy app` → OK.
- `docker compose build backend` → OK.
- Backend en contenedor ejecutó `alembic upgrade head` y respondió `GET /api/v1/health` → `{"status":"ok"}`.

## Criterio de salida

El gate de Fase 3 se cumple cuando el propietario valida que las migraciones aplican limpio en su entorno y autoriza la Fase 4 — Autenticación y RBAC.
