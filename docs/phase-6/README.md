# Fase 6 — Motor financiero y préstamos

## Estado

- **Fase:** 6 — Motor financiero y préstamos
- **Estado:** completada y validada por el propietario
- **Gate:** ejemplo canónico y casos límite pasan → **cumplido y aprobado**
- **Migración:** sin cambios de esquema; head vigente `2cb564c21d57`

## Objetivo

Implementar el motor `FLAT_TOTAL_TERM`, la generación determinista de cronogramas, la formalización de préstamos con snapshot de condiciones y el versionado de frecuencia, sin incorporar todavía pagos, reversiones ni condonaciones.

## Alcance implementado

### Motor financiero puro

- Cálculo de interés total sobre el capital inicial.
- Total a devolver y cuota base con redondeo `ROUND_HALF_UP`.
- Última cuota ajustada para que la suma coincida exactamente con el total contractual.
- Desglose determinista de capital e interés por cuota.
- Reglas de fechas para frecuencia diaria, semanal, quincenal, mensual y personalizada.
- Regla mensual de día ancla con ajuste a fin de mes.
- Aplicación de calendario: traslado al siguiente día habilitado conservando fecha original, fecha ajustada y motivo.
- Validaciones de capital, tasa, plazo, configuración de frecuencia y total mínimo por cuota.

### Préstamos

- Formalización inmediata de préstamos; no hay borradores en esta fase.
- Snapshot inmutable de condiciones originales en `loan_original_terms`.
- Cronograma versión 1 en estado `VIGENTE`.
- Cuotas con capital, interés, total, saldos y estado inicial `PENDIENTE`.
- Listado y consulta con alcance por rol y tenant.
- Cambio de frecuencia con nueva versión de cronograma:
  - versión anterior pasa a `HISTORICO`;
  - se conservan sus cuotas;
  - nueva versión `VIGENTE` con fechas recalculadas;
  - motivo y autorización auditados.
- Al cierre de Fase 6 se bloqueaba la reprogramación con pagos o condonaciones. La Fase 7 habilitó el cambio preservando las cuotas con movimientos y recalculando únicamente las cuotas posteriores.

### Calendario

- Endpoints para que el propietario consulte, cree y elimine excepciones de su tenant.
- Las reglas globales son visibles pero no editables desde el endpoint de tenant.
- Una regla del prestamista prevalece sobre una regla global para la misma fecha.
- Los cambios de calendario no modifican cronogramas ya formalizados.

## Endpoints implementados

| Método | Endpoint | Acceso | Regla principal |
|---|---|---|---|
| `GET` | `/api/v1/loans` | Owner, cobrador, prestatario | Owner ve su cartera; cobrador solo asignados; prestatario solo propios |
| `POST` | `/api/v1/loans` | `LENDER_OWNER` | Formaliza, calcula y genera cronograma v1 |
| `GET` | `/api/v1/loans/{id}` | Owner, cobrador asignado, prestatario propio | Incluye snapshot y cronograma vigente |
| `GET` | `/api/v1/loans/{id}/schedule` | Owner, cobrador asignado, prestatario propio | Devuelve el cronograma vigente |
| `POST` | `/api/v1/loans/{id}/frequency-change` | `LENDER_OWNER` | Crea nueva versión y conserva la anterior |
| `GET` | `/api/v1/calendar-exceptions` | `LENDER_OWNER` | Reglas globales + reglas del tenant |
| `POST` | `/api/v1/calendar-exceptions` | `LENDER_OWNER` | Crea excepción del tenant |
| `DELETE` | `/api/v1/calendar-exceptions/{id}` | `LENDER_OWNER` | Elimina solo excepciones del tenant |

Filtros de listado de préstamos: `borrower_id` y `status`.

## Matriz RBAC de la fase

| Acción | Admin plataforma | Prestamista | Cobrador | Prestatario |
|---|---:|---:|---:|---:|
| Crear/formalizar préstamo | No | Sí | No | No |
| Cambiar frecuencia | No | Sí | No | No |
| Listar préstamos | No | Cartera propia | Asignados | Propios |
| Consultar préstamo | No | Cartera propia | Asignados | Propios |
| Consultar cronograma | No | Cartera propia | Asignados | Propio |
| Gestionar calendario | No | Sí | No | No |

- Recursos de otro tenant devuelven `404`.
- UUIDs manipulados no permiten acceso cruzado.
- El prestatario se resuelve mediante `BorrowerPortalAccount`.
- El cobrador se resuelve mediante `CollectorAssignment` activa por préstamo.

## Decisiones técnicas

- **D6-01 — Primera cuota:** la cuota `n` vence a `n` intervalos desde `start_date`. La primera cuota no vence el mismo día del desembolso.
- **D6-02 — Redondeo de cuota:** cuota base con `ROUND_HALF_UP`; última cuota por diferencia. Si el importe es demasiado pequeño y el redondeo produciría una última cuota negativa, se usa el piso y la última conserva el remanente.
- **D6-03 — Desglose capital/interés:** el interés se reparte proporcionalmente al total de cada cuota en centavos enteros; los centavos residuales se asignan desde la última cuota hacia atrás y el capital es el remanente de cada cuota. Las sumas deben coincidir exactamente.
- **D6-04 — Frecuencia mensual:** se conserva el día ancla original y se ajusta al último día del mes cuando corresponde.
- **D6-05 — Frecuencia personalizada:** solo acepta `frequency_config = {"interval_days": N}` con `N` entre 1 y 365.
- **D6-06 — Plazo máximo:** 1.000 cuotas, como límite operativo del MVP.
- **D6-07 — Calendario por defecto:** todos los días están habilitados; solo las excepciones cambian el comportamiento.
- **D6-08 — Precedencia de calendario:** regla del prestamista sobre regla global; dentro del mismo ámbito, la última regla creada prevalece.
- **D6-09 — Fechas del cronograma:** `scheduled_due_date` conserva la fecha contractual; `adjusted_due_date` guarda la fecha efectiva; el motivo solo se registra cuando hay traslado.
- **D6-10 — Formalización inmediata:** `POST /loans` crea el préstamo ya formalizado. No se implementan borradores en el MVP.
- **D6-11 — Snapshot:** `LoanOriginalTerms` guarda las condiciones originales en JSON y no se modifica al cambiar la frecuencia.
- **D6-12 — Versionado:** cambiar la frecuencia crea una nueva versión `VIGENTE` y marca la anterior como `HISTORICO`; las cuotas históricas no se eliminan.
- **D6-13 — Reprogramación con pagos:** bloqueada al cierre de Fase 6. Fase 7 preserva las cuotas hasta la última con movimientos y recalcula las pendientes posteriores; el ancla es la fecha ajustada de la última cuota preservada.
- **D6-14 — Estados:** el préstamo nace `ACTIVO` y las cuotas `PENDIENTE`; `ATRASADO`/`VENCIDA`/`PAGADA`/`CERRADO` se derivan en fases de pagos y cobranzas.
- **D6-15 — Calendario configurable:** el propietario gestiona excepciones de su tenant; las reglas globales quedan como catálogo de referencia de solo lectura en esta fase.
- **D6-16 — Sin migración:** el esquema de Fase 3 ya contiene las tablas y constraints necesarios; Fase 6 no requiere migración Alembic.
- **D6-17 — Auditoría:** se auditan `LOAN_FORMALIZED`, `LOAN_SCHEDULE_VERSION_CREATED`, `LOAN_FREQUENCY_CHANGED` y los cambios de calendario.

## Modelo de datos reutilizado

- `loans`: condiciones contractuales y versión vigente.
- `loan_original_terms`: snapshot inmutable de la formalización.
- `loan_schedule_versions`: versiones `VIGENTE` / `HISTORICO`.
- `installments`: cuotas, fechas original/ajustada, componentes, saldos y estado.
- `calendar_exceptions`: reglas globales y por prestamista.

No se agregaron tablas, columnas ni índices en esta fase.

## Validación ejecutada

- `pytest` → **68 pruebas aprobadas** (20 nuevas de Fase 6).
- `ruff check .` → OK.
- `mypy app` → OK.
- `alembic current` → `2cb564c21d57 (head)`, sin migración nueva.
- `docker compose build backend` → OK.
- Backend en contenedor respondió `GET /api/v1/health` con `{"status":"ok"}`.
- OpenAPI expone los endpoints de préstamos y calendario.

La migración vigente fue extendida en Fase 7; consultar el estado actualizado en [docs/roadmap-status.md](../roadmap-status.md).

## Pruebas de seguridad y dominio cubiertas

- Ejemplo canónico `1000 / 15% / 24` con 23 cuotas de `47,92` y última de `47,84`.
- Sumas exactas de capital, interés y total.
- Casos de tasa cero, división no exacta y cuotas muy pequeñas.
- Frecuencias diaria, semanal, quincenal, mensual y personalizada.
- Día ancla mensual 31 con ajuste a febrero, abril y junio.
- Traslado por día no habilitado conservando fecha original.
- Regla local que habilita una fecha deshabilitada globalmente.
- Owner formaliza; admin plataforma, cobrador y prestatario no pueden crear.
- Aislamiento entre tenants en listado, detalle, cronograma y reprogramación.
- Cobrador solo ve préstamos con asignación activa.
- Prestatario solo ve préstamos de su vínculo portal.
- Prestatario inactivo no recibe préstamos nuevos.
- Validación de préstamo inválido: frecuencia personalizada, plazo, capital y tasa.
- Rechazo de totales que exceden la precisión `NUMERIC(14,2)`.
- Cambio de frecuencia crea versión 2, conserva versión 1 y audita el motivo.
- Reprogramación bloqueada con pagos registrados.
- CRUD de calendario por propietario, aislamiento entre tenants y bloqueo a cobradores/admin.

## Fuera de alcance / pendiente

- Registro de pagos, allocations, excedentes y saldo a favor.
- Reversiones y condonaciones.
- Actualización automática de cuotas vencidas y préstamos atrasados.
- Reprogramación con movimientos, ya habilitada en Fase 7.
- Mora, penalidades, seguros o comisiones.
- Dashboard, reportes y cortes diarios.
- Administración de feriados globales desde API de plataforma.
- Interfaz React para préstamos y calendario.
- Revisión legal de tasas, contratos y divulgaciones en Bolivia.
- RLS como defensa adicional.

## Criterio de salida

El gate se cumple con el motor puro, el ejemplo canónico, los casos límite, la generación de cronogramas, el snapshot y el versionado aprobados técnicamente. **Fase 6 completada y aprobada por el propietario.** La Fase 7 fue autorizada e implementada; su estado de validación se mantiene en [docs/roadmap-status.md](../roadmap-status.md).
