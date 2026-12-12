# Kapita — Plataforma de préstamos y cobranzas (Bolivia)

Kapita (capital y crecimiento) es una plataforma web para digitalizar la gestión de préstamos, cuotas y cobranzas en Bolivia, reemplazando tarjetas físicas y registros manuales.

## Estado del proyecto

| Fase | Nombre | Estado |
|---|---|---|
| 1 | Análisis y arquitectura | **Completada y validada** |
| 2 | Infraestructura base | **Completada y validada** |
| 3 | Base de datos y migraciones | **Completada y validada** |
| 4 | Autenticación y RBAC | **Completada y validada** |
| 5 | Prestatarios y portal | **Completada y validada** |
| 6 | Motor financiero y préstamos | **Completada y validada** |
| 7 | Pagos, abonos, reversiones y condonaciones | **Completada y aprobada por el propietario** |
| 8 | Cobranzas y asignaciones | **Completada y aprobada por el propietario** |
| 9 | Interfaz operativa | **Completada y aprobada por el propietario** |
| 10 | Dashboard y reportes | Completada y aprobada por el propietario |
| 11 | Endurecimiento y despliegue | En desarrollo; autorizada por el propietario |

> No se avanza de fase sin autorización explícita.

## Alcance MVP

- **Mercado inicial:** Bolivia.
- **Moneda:** BOB (bolivianos), `NUMERIC(14,2)`, nunca `FLOAT`.
- **Roles:** Administrador de plataforma, Prestamista, Prestamista de solo consulta, Cobrador, Prestatario.
- **Aislamiento:** plataforma individual por prestamista, con aislamiento de datos por tenant.
- **Funcionalidades:** autenticación y permisos, prestatarios, préstamos, frecuencia personalizada, cronograma automático, asignación de cobradores por préstamo, pagos completos y abonos parciales, historial/auditoría, portal del prestatario, dashboard y reportes básicos.

## Stack definido

| Capa | Tecnología |
|---|---|
| Frontend | React + TypeScript + Tailwind CSS |
| Backend | Python + FastAPI |
| Base de datos | PostgreSQL (Supabase como PostgreSQL gestionado) |
| ORM | SQLAlchemy 2 |
| Migraciones | Alembic |
| Infraestructura | Docker + Docker Compose |
| Despliegue previsto | Render (free tier inicialmente) |

## Decisiones aprobadas (Fase 1)

### Principales (P-01 a P-08)
- **P-01:** Abonos parciales distribuidos proporcionalmente entre capital e interés pendientes de la cuota seleccionada.
- **P-02:** Excedentes no se aplican silenciosamente; confirmación para aplicar a siguientes cuotas en orden cronológico o mantener saldo a favor. Sin distribución automática en MVP inicial.
- **P-03:** Condonación parcial/total de capital, interés o ambos; prestamista autoriza/ejecuta; cobrador solo solicita.
- **P-04:** Reversiones parciales/totales con motivo, solicitante, autorizador, referencia; sin eliminación física del pago.
- **P-05:** Vencimiento en día no habilitado se traslada al siguiente día habilitado; se conserva fecha original, ajustada y motivo.
- **P-06:** RBAC con separación de responsabilidades; backend como barrera de seguridad.
- **P-07:** Supabase como PostgreSQL gestionado; autenticación propia en FastAPI; sin Supabase Auth/Storage/Data API directa desde frontend inicialmente.
- **P-08:** Diaria=1 día, semanal=7 días desde inicio, quincenal=15 días desde inicio, mensual=mismo día ancla con ajuste al último día disponible, personalizada=1-365 días.

### Subdecisiones (P-01-S1 a P-08-S1)
- **P-01-S1:** Redondeo determinista a 2 decimales; segundo componente por diferencia; no exceder saldos; pruebas límite obligatorias.
- **P-02-S1:** Cobrador puede confirmar excedente con instrucción expresa del prestatario; se registra quién/cuándo/opción; sin confirmación queda como saldo a favor.
- **P-02-S2:** Saldo a favor como entidad independiente (`BorrowerCreditBalance`) con movimientos (`BorrowerCreditTransaction`); no expira automáticamente; no consumo sin confirmación; devolución en efectivo fuera de MVP.
- **P-03-S1:** Estados cuota: `PENDIENTE`, `PARCIAL`, `PAGADA`, `VENCIDA`, `LIQUIDADA_POR_CONDONACION`; pago+condonación => `LIQUIDADA_POR_CONDONACION`. Estados préstamo: `ACTIVO`, `ATRASADO`, `CERRADO`, `CANCELADO`.
- **P-04-S1:** Reversión revierte exactamente allocations originales; genera movimientos inversos; no redistribuye pagos posteriores; advertir operaciones dependientes.
- **P-05-S1:** Calendario referencia Bolivia con administración manual de feriados locales/excepciones; sin API externa requerida; cambios no modifican préstamos formalizados.
- **P-06-S1:** RBAC + comprobación de propiedad/recurso/organización/asignación; matriz técnica por endpoint; pruebas obligatorias de acceso cruzado.
- **P-07-S1:** React no conecta directo a PostgreSQL; credenciales privilegiadas en servidor; RLS como defensa adicional, no sustituto; Argon2id/equivalente; backups y restauración documentados.
- **P-08-S1:** Mensual conserva día ancla original; personalizada 1-365; cambio de frecuencia tras formalización requiere autorización, versiona cronograma, conserva histórico, no modifica cuotas pagadas.

### Regla financiera canónica
- **FLAT_TOTAL_TERM:** interés una sola vez sobre capital inicial; tasa = porcentaje total del préstamo. Ejemplo aprobado: Bs 1000, 15%, interés 150, total 1150, 24 cuotas: 23x47.92 + 47.84.

## Estado y coordinación

- [Roadmap y estado actual](docs/roadmap-status.md)

## Documentación Fase 1

- [Índice Fase 1](docs/phase-1/README.md)
- [Requisitos](docs/phase-1/requirements.md)
- [Reglas de negocio](docs/phase-1/business-rules.md)
- [Arquitectura](docs/phase-1/architecture.md)
- [Modelo de datos conceptual](docs/phase-1/data-model.md)
- [Flujos](docs/phase-1/flows.md)
- [Matriz RBAC](docs/phase-1/rbac-matrix.md)
- [Riesgos](docs/phase-1/risks.md)
- [Roadmap](docs/phase-1/roadmap.md)
- [ADR 0001 - Decisiones iniciales](docs/phase-1/adrs/0001-initial-decisions.md)
- [Preguntas abiertas / especificaciones pendientes](docs/phase-1/open-questions.md)

## Documentación Fase 2

- [Resumen Fase 2 - Infraestructura base](docs/phase-2/README.md)

## Documentación Fase 3

- [Resumen Fase 3 - Base de datos y migraciones](docs/phase-3/README.md)

## Documentación Fase 4

- [Resumen Fase 4 - Autenticación y RBAC](docs/phase-4/README.md)
- [Matriz RBAC técnica por endpoint](docs/phase-4/rbac-technical-matrix.md)

## Documentación Fase 5

- [Resumen Fase 5 - Prestatarios y portal base](docs/phase-5/README.md)

## Documentación Fase 6

- [Resumen Fase 6 - Motor financiero y préstamos](docs/phase-6/README.md)
- [Motor FLAT_TOTAL_TERM, cronogramas y vectores de prueba](docs/phase-6/financial-engine.md)

## Documentación Fase 7

- [Pagos, saldo a favor, reversiones y condonaciones](docs/phase-7/README.md)

## Documentación Fase 8

- [Cobranzas, asignaciones y permisos](docs/phase-8/README.md)

## Documentación Fase 9

- [Interfaz operativa, flujos y validación](docs/phase-9/README.md)

## Documentación Fase 10

- [Dashboard y reportes](docs/phase-10/README.md)

## Documentación Fase 11

- [Endurecimiento, respaldos y preparación de despliegue](docs/phase-11/README.md)
- [Validación de aislamiento y respaldo (2026-12-10)](docs/phase-11/isolation-and-backup-validation.md)
- [Despliegue de staging en Render + Supabase](docs/phase-11/render-staging-deploy.md)

## Ejecución local (Fase 2)

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: http://localhost:5173
- Backend health: http://localhost:8000/api/v1/health
- Si el puerto 5432 del equipo está ocupado, utiliza
  `POSTGRES_PORT=15432 docker compose up -d --build`. El backend aplica las migraciones
  automáticamente al iniciar: respalda la base existente antes de actualizarla.

Para ejecución sin Docker y comandos de calidad/pruebas, ver [docs/phase-2/README.md](docs/phase-2/README.md).

### Autenticación (Fase 4)

Configura `JWT_SECRET_KEY` y, opcionalmente, `PLATFORM_ADMIN_EMAIL` / `PLATFORM_ADMIN_PASSWORD` en `.env`. El entrypoint aplica migraciones y ejecuta el seed antes de iniciar la API. Los usuarios de tenant hacen login con `lender_slug`; el admin plataforma, sin slug. Ver [docs/phase-4/README.md](docs/phase-4/README.md).

En Docker Compose y producción, cinco intentos fallidos para el mismo correo,
organización y origen bloquean esa combinación durante 15 minutos. La
configuración de proxy y los límites de esta protección se explican en
[docs/phase-11/README.md](docs/phase-11/README.md).

### Prestatarios y portal (Fase 5)

El propietario gestiona prestatarios en `/api/v1/borrowers` y provisiona su cuenta portal en `/api/v1/borrowers/{id}/portal-account`. El prestatario inicia sesión con `lender_slug` y consulta su registro en `/api/v1/borrowers/me`. Los cobradores solo ven prestatarios con asignación activa. Ver [docs/phase-5/README.md](docs/phase-5/README.md).

### Préstamos y cronogramas (Fase 6)

El propietario formaliza préstamos en `POST /api/v1/loans`; el backend calcula `FLAT_TOTAL_TERM`, guarda el snapshot y genera el cronograma. La consulta está disponible para owner, cobrador asignado y prestatario propietario del préstamo. El cambio de frecuencia crea una nueva versión del cronograma. Las excepciones de calendario se gestionan en `/api/v1/calendar-exceptions`. Ver [docs/phase-6/README.md](docs/phase-6/README.md) y [docs/phase-6/financial-engine.md](docs/phase-6/financial-engine.md).

### Pagos y ajustes financieros (Fase 7)

El backend registra pagos en `POST /api/v1/loans/{id}/payments`, consulta el historial por préstamo, gestiona excedentes y saldos a favor, y permite solicitar/aplicar reversiones y condonaciones con permisos por rol. La aplicación de saldo a favor requiere confirmación explícita. Los detalles de permisos, reglas, endpoints y validación están en [docs/phase-7/README.md](docs/phase-7/README.md).

### Cobranzas y asignaciones (Fase 8)

El prestamista administra asignaciones múltiples de cobradores por préstamo. La cola `GET /api/v1/collections/queue` presenta cuotas con vencimiento hoy o vencido; el backend limita la cartera y los pagos del cobrador a sus asignaciones activas. Ver [docs/phase-8/README.md](docs/phase-8/README.md).

### Cobradores y arqueos (aprobados por el propietario)

El prestamista administra cobradores, cartera y arqueos; el cobrador consulta sus propios
cobros y presenta el efectivo. Los pagos desde el 06-12-2026, hora de Bolivia, se incluyen
una sola vez. Las reversiones requieren verificar el efectivo físico y los métodos
desconocidos requieren clasificación. Las entregas parciales permanecen en la rendición,
el faltante exige justificación y no se confirma hasta completarlo. No se crean pagos ni
deudas por las entregas. El detalle muestra quién registró cada entrega y quién confirmó
la recepción; si una cuenta no tiene nombre, muestra su correo. Ver [estado y límites](docs/roadmap-status.md).
Cada usuario puede cambiar su contraseña desde la opción junto a su cuenta; todas sus
sesiones se cierran y debe ingresar nuevamente. El propietario de la organización también
puede editar el nombre visible desde **Configuración**; el identificador usado en el login
no cambia.

### Interfaz operativa (Fase 9)

La interfaz React integra acceso por rol, cartera, prestatarios, cronogramas, pagos y ajustes, y asignaciones de cobradores. La Fase 9 fue aprobada el 2026-12-04. Ver [docs/phase-9/README.md](docs/phase-9/README.md).

### Dashboard y reportes (Fase 10)

El resumen presenta saldo activo por cobrar, cuotas vencidas y con vencimiento hoy, recaudación neta y condonaciones aplicadas por separado. Los filtros usan `America/La_Paz`; la Fase 10 fue aprobada por el propietario. La Fase 11 está en desarrollo; el despliegue real sigue pendiente de autorización específica. Ver [docs/phase-10/README.md](docs/phase-10/README.md) y [docs/phase-11/README.md](docs/phase-11/README.md).

### Validación de aislamiento y respaldo

La suite incluye pruebas de aislamiento por identificador entre dos organizaciones y pruebas directas de RLS. El simulacro de respaldo crea una base descartable con datos sintéticos, la respalda, la restaura y verifica esquema, tablas, invariantes financieras, RLS y API:

```bash
cd backend
TEST_DATABASE_URL='postgresql+psycopg://appcredito:appcredito@localhost:15432/appcredito_test' \
  .venv/bin/pytest -p no:warnings

cd ..
./scripts/backup_restore_drill.sh
```

Resultado del 2026-12-10: **170 pruebas backend** y **78 verificaciones de restauración** aprobadas. Sigue pendiente repetir el aislamiento en staging y restaurar el respaldo operativo. Ver [docs/phase-11/isolation-and-backup-validation.md](docs/phase-11/isolation-and-backup-validation.md).

## Reglas de trabajo

- Trabajar solo en la fase solicitada/autorizada.
- Analizar antes de modificar.
- No inventar requisitos ni decisiones financieras ambiguas.
- No modificar archivos sin explicación y autorización previa.
- Mantener separación frontend/backend/base de datos.
- Centralizar reglas financieras en backend.
- Aplicar seguridad multi-prestamista desde el diseño.
- Usar buenas prácticas, tipado, validaciones y pruebas automatizadas.
- Documentar decisiones técnicas y actualizar README.
- No avanzar de fase sin autorización.

## Referencia externa

Se analizó AtomCredit como referencia conceptual de solo lectura. **No se copió código**. AtomCredit no tiene licencia explícita en raíz; cualquier reutilización de código requeriría autorización/licencia. Los hallazgos se documentan en la Fase 1.