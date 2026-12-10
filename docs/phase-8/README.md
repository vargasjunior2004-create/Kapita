# Fase 8 — Cobranzas y asignaciones

## Alcance implementado

El backend permite al prestamista asignar varios cobradores activos a un mismo préstamo, consultar el historial y desactivar asignaciones sin borrar sus registros. Un mismo cobrador no puede tener dos asignaciones activas para el mismo préstamo; repetir una asignación activa devuelve el vínculo existente.

La cola incluye cuotas vigentes con saldo pendiente cuyo vencimiento efectivo es hoy o anterior. Para clasificar el vencimiento se usa `adjusted_due_date` cuando existe; de lo contrario, `scheduled_due_date`. La fecha por defecto corresponde al día actual en `America/La_Paz`.

El prestamista consulta la cartera completa de su organización. El cobrador solo consulta préstamos y cuotas con una asignación activa propia. Los pagos siguen usando el endpoint de Fase 7 y se rechazan para cobradores sin asignación activa.

## Endpoints

Todos requieren autenticación:

| Método | Endpoint | Permiso |
|---|---|---|
| `GET` | `/api/v1/collections/queue?bucket=today\|overdue\|all&as_of=YYYY-MM-DD` | Prestamista o cobrador; el cobrador solo ve su cartera asignada |
| `GET` | `/api/v1/loans/{loan_id}/assignments` | Prestamista ve el historial; cobrador ve sus vínculos en préstamos asignados |
| `POST` | `/api/v1/loans/{loan_id}/assignments` | Solo prestamista del tenant |
| `DELETE` | `/api/v1/loans/{loan_id}/assignments/{assignment_id}` | Solo prestamista del tenant |

`bucket` usa `today` por defecto. `overdue` devuelve cuotas con vencimiento efectivo anterior a `as_of`; `all` incluye vencidas y con vencimiento en esa fecha. Todas excluyen cuotas sin saldo y préstamos cerrados/cancelados.

El alta y la baja generan eventos append-only `COLLECTOR_ASSIGNED_TO_LOAN` y `COLLECTOR_UNASSIGNED_FROM_LOAN`. Desasignar cambia el estado a `INACTIVE` y conserva la fila histórica.

## Persistencia y migración

La tabla `collector_assignments` existente conserva los vínculos históricos. La migración `c18f4ab92d70` añade un índice único parcial para impedir duplicados activos por `(loan_id, collector_user_id)`, manteniendo permitidos varios cobradores distintos en el mismo préstamo.

## Validación

- Suite completa backend: **78 pruebas aprobadas**.
- Ruff en los archivos modificados y `mypy`: aprobados.
- Alembic: `upgrade head`, `downgrade base` y `upgrade head`: aprobados.
- Se mantiene una advertencia deprecada externa de Starlette sobre `httpx` en `TestClient`.

## Pendiente

- Interfaz React para asignar cobradores y operar la cola, implementada y aprobada por el propietario como parte de la Fase 9. Ver [docs/phase-9/README.md](../phase-9/README.md).

La Fase 8 fue aprobada por el propietario el 2026-12-04.
