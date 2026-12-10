# Fase 7 — Pagos, abonos, reversiones y condonaciones

## Estado

- **Implementación backend:** completada.
- **Validación del propietario:** aprobada; Fase 7 completada.
- **Migraciones propias de la fase:** `8d64f3bc1210` y `4a00b6f93e2e`; el head actual del proyecto es `c18f4ab92d70` (Fase 8).
- **Interfaz React:** implementada en la Fase 9; esta fase implementó el flujo y las invariantes en FastAPI. Ver [docs/phase-9/README.md](../phase-9/README.md).

## Alcance implementado

- Registro de pagos completos y parciales con importes `Decimal` en BOB.
- Distribución proporcional entre capital e interés pendientes de cada cuota.
- Aplicación confirmada de excedentes a cuotas siguientes en orden cronológico.
- Saldo a favor independiente, no expirable, con movimientos y consulta por prestatario.
- Aplicación explícita de saldo a favor a las cuotas seleccionadas y siguientes.
- Solicitudes y decisiones de condonación.
- Reversiones parciales/totales con conservación de pagos y allocations originales.
- Estados de cuotas y préstamos recalculados dentro de la transacción financiera.
- Reprogramación de frecuencia posterior a pagos/condonaciones conservando las cuotas afectadas.
- Auditoría append-only para operaciones financieras críticas.

## Reglas operativas

### Pagos y excedentes

`POST /api/v1/loans/{loan_id}/payments` registra el importe efectivamente recibido. Se aplica primero a la cuota seleccionada, proporcionalmente a sus saldos pendientes. Con confirmación explícita, el resto se aplica a cuotas posteriores en orden cronológico; si no hay confirmación o el excedente no alcanza a cubrir cuotas futuras, se mantiene como saldo a favor.

La resolución explícita exige `excess_resolution` y `confirmation_source`. Un cobrador solo puede actuar con `BORROWER_INSTRUCTION`; el prestamista puede registrar instrucción del prestatario o `LENDER_DECISION`. Sin confirmación, no se crea una resolución confirmada: el excedente genera directamente un movimiento de crédito.

La solicitud acepta `idempotency_key`, única por prestamista, para que reintentar un registro no duplique el pago. Si se reutiliza con datos distintos, la API responde `409`.

### Saldo a favor

- `GET /api/v1/borrowers/{borrower_id}/credit-balance` devuelve el saldo disponible.
- `POST /api/v1/borrowers/{borrower_id}/credit-applications` aplica un monto a la cuota elegida y las posteriores.
- La aplicación requiere `confirmation_source`; un cobrador solo puede usar `BORROWER_INSTRUCTION`.
- Los movimientos se consumen por origen, del más antiguo al más reciente, y mantienen desglose de capital/interés.
- Si se revierte el pago de origen, el prestamista debe revisar las operaciones dependientes; al aprobar, el sistema restaura las cuotas afectadas y revierte el crédito correspondiente.

### Condonaciones

- El prestamista crea y aplica una condonación directamente.
- El cobrador solo crea solicitudes `SOLICITADA`.
- El prestamista decide en `POST /api/v1/condonations/{condonation_id}/decision`.
- El motivo es obligatorio y el importe se valida por componente contra el saldo actual.
- Si una cuota llega a saldo cero por condonación, queda `LIQUIDADA_POR_CONDONACION`.

### Reversiones

- El prestamista puede solicitar y aplicar la reversión directamente; el cobrador solo puede solicitarla.
- Las solicitudes del cobrador se resuelven en `POST /api/v1/payment-reversals/{reversal_id}/decision`.
- Cada reversión identifica las allocations originales y crea sus movimientos inversos; nunca elimina ni redistribuye pagos.
- Las operaciones posteriores dependientes requieren confirmación explícita de revisión antes de autorizar.
- El importe no puede superar allocations ni crédito de origen todavía reversible.

### Estados y reprogramación

- Las cuotas sin saldo quedan `PAGADA` o `LIQUIDADA_POR_CONDONACION`; las cuotas con pago parcial quedan `PARCIAL`.
- El préstamo se cierra cuando no quedan saldos; si tiene cuotas vencidas con saldo queda `ATRASADO`.
- Al cambiar la frecuencia, se preservan las cuotas hasta la última cuota con pago o condonación. Las cuotas posteriores se recalculan sin alterar el snapshot contractual.
- Los nuevos vencimientos se anclan a la fecha ajustada de la última cuota preservada (o a su fecha contractual si no tuvo ajuste). El cronograma visible combina, por número de cuota, la versión más reciente disponible.

## Endpoints

| Método | Endpoint | Acceso | Función |
|---|---|---|---|
| `POST` | `/api/v1/loans/{loan_id}/payments` | Prestamista, cobrador asignado | Registrar pago, allocation y eventual excedente |
| `GET` | `/api/v1/loans/{loan_id}/payments` | Prestamista, cobrador asignado, prestatario propietario | Consultar historial |
| `GET` | `/api/v1/payments/{payment_id}` | Roles autorizados sobre el préstamo | Consultar pago, allocations, resolución y reversiones |
| `POST` | `/api/v1/loans/{loan_id}/condonations` | Prestamista, cobrador asignado | Aplicar condonación o crear solicitud |
| `GET` | `/api/v1/loans/{loan_id}/condonations` | Roles autorizados sobre el préstamo | Consultar historial |
| `POST` | `/api/v1/condonations/{condonation_id}/decision` | Prestamista del tenant | Aprobar o rechazar solicitud |
| `POST` | `/api/v1/payments/{payment_id}/reversals` | Prestamista, cobrador asignado | Aplicar reversión o crear solicitud |
| `POST` | `/api/v1/payment-reversals/{reversal_id}/decision` | Prestamista del tenant | Aprobar o rechazar solicitud |
| `GET` | `/api/v1/borrowers/{borrower_id}/credit-balance` | Prestamista, cobrador asignado, prestatario propietario | Consultar saldo a favor |
| `POST` | `/api/v1/borrowers/{borrower_id}/credit-applications` | Prestamista, cobrador asignado | Aplicar saldo a favor con confirmación |

El administrador de plataforma no tiene acceso operativo a pagos, saldos, reversiones ni condonaciones. Las consultas y escrituras validan tenant; el cobrador requiere asignación activa al préstamo.

## Datos y migraciones

- `8d64f3bc1210`: clave de idempotencia por prestamista, enlace de reversiones a movimientos de crédito y componentes de capital/interés.
- `4a00b6f93e2e`: vínculo de restitución al movimiento original de aplicación de crédito.
- Se conservan `Payment`, `PaymentAllocation`, `PaymentReversal`, `ReversalAllocation`, `Condonation`, `BorrowerCreditBalance`, `BorrowerCreditTransaction` y `AuditEvent`.
- Los importes persisten como `NUMERIC(14,2)`; ningún cálculo financiero usa `FLOAT`.
- Los cambios de saldo y auditoría se confirman en la misma transacción de base de datos.

## Validación técnica

- Suite backend: **75 pruebas aprobadas**.
- Ruff en los archivos modificados y `mypy` pasan; upgrade/downgrade/re-upgrade de Alembic validado.
- Casos Fase 7: redondeo proporcional, idempotencia, abonos y centavos, excedentes, aplicación/restauración de crédito, reversiones dependientes, autorización de cobradores/propietarios y reprogramación con movimientos.
- `ruff check app tests`: aprobado.
- `mypy app`: aprobado.
- Alembic: upgrade a `head`, downgrade a `base` y upgrade nuevamente, en PostgreSQL 16 aislado.

## Fuera de alcance

- Interfaz React para registrar pagos y resolver solicitudes.
- Cobranzas y asignación de cobradores (Fase 8).
- Mora, penalidades, reportes y dashboard.
- Devolución de saldo a favor en efectivo.
- Integración con pasarelas de pago.
