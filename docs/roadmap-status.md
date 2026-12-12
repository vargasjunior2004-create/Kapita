# Kapita — Roadmap y estado del proyecto

> Documento de contexto para coordinación entre agentes y propietarios.  
> **Fecha de actualización:** 2026-12-12
> **Workspace:** `/home/junior/AppCredito` (repositorio Git)

## 1. Resumen del proyecto

Kapita (capital y crecimiento) es una plataforma web para digitalizar préstamos, cuotas y cobranzas en Bolivia, reemplazando tarjetas físicas y registros manuales.

- **Mercado inicial:** Bolivia
- **Moneda:** BOB, `NUMERIC(14,2)`, nunca `FLOAT`
- **Roles:** Administrador de plataforma, Prestamista, Prestamista de solo consulta, Cobrador, Prestatario
- **Aislamiento:** plataforma individual por prestamista (`lender_id` / tenant)
- **Regla financiera canónica:** `FLAT_TOTAL_TERM` — interés calculado una sola vez sobre capital inicial; tasa = porcentaje total del préstamo. Ejemplo: Bs 1000, 15%, interés 150, total 1150, 24 cuotas diarias: 23x47.92 + 47.84.

## 2. Stack definido

| Capa | Tecnología |
|---|---|
| Frontend | React + TypeScript + Tailwind CSS |
| Backend | Python + FastAPI |
| Base de datos | PostgreSQL (Supabase como PostgreSQL gestionado en objetivo; PostgreSQL local en Docker para desarrollo) |
| ORM | SQLAlchemy 2 |
| Migraciones | Alembic |
| Infraestructura | Docker + Docker Compose |
| Despliegue previsto | Render (free tier inicialmente) |

## 3. Estado por fases

| Fase | Nombre | Estado | Gate de salida |
|---|---|---|---|
| 1 | Análisis y arquitectura | **Completada y validada** | Validación propietario + autorización Fase 2. **Cumplido.** |
| 2 | Infraestructura base | **Completada y validada** | Stack base ejecuta local. **Cumplido por validación del propietario.** |
| 3 | Base de datos y migraciones | **Completada y validada** | Migraciones aplican limpio. **Cumplido en PostgreSQL 16 local y validado por el propietario.** |
| 4 | Autenticación y RBAC | **Completada y validada** | Matriz RBAC implementada y probada. **Cumplido con 37 pruebas aprobadas y validado por el propietario.** |
| 5 | Prestatarios y portal base | **Completada y validada** | Acceso por rol validado. **Cumplido: 48 pruebas aprobadas y validado por el propietario.** |
| 6 | Motor financiero y préstamos | **Completada y validada** | Ejemplo canónico y casos límite pasan. **Cumplido: 68 pruebas aprobadas y validado por el propietario.** |
| 7 | Pagos, abonos, reversiones, condonaciones | **Completada y validada** | Invariantes financieras probadas y validadas técnicamente. **Validación del propietario aprobada.** |
| 8 | Cobranzas y asignaciones | **Completada y aprobada por el propietario** | Asignación por préstamo, cola día/vencidas y permisos probados. **Aprobada el 2026-12-04.** |
| 9 | Interfaz operativa | **Completada y aprobada por el propietario** | Aprobada el 2026-12-04. |
| 10 | Dashboard y reportes | **Completada y aprobada por el propietario** | Métricas Q-03 y zona horaria Q-06 definidas; aprobada el 2026-12-05. |
| 11 | Endurecimiento y despliegue | **En desarrollo; demo sin desplegar y datos reales bloqueados** | Aislamiento validado localmente y en staging; falta resolver respaldos (Supabase Free no ofrece copias automáticas nativas), definir RTO y completar revisión previa al despliegue. |

## 4. Fase actual y siguiente

### Ampliación: cobradores, dashboard y arqueos (aprobada por el propietario)

- El prestamista administra cobradores y asignaciones por préstamo, incluyendo reasignación
  transaccional sin retirar a otros cobradores. El cobrador ve su propia actividad; el
  dashboard financiero y los reportes generales son exclusivos del prestamista.
- La migración `a6394e5712a1` añade arqueos, pagos vinculados, entregas y revisiones.
  Los pagos existentes son la fuente de verdad; las entregas no crean pagos ni deudas.
- Se consideran pagos desde el **06-12-2026** en `America/La_Paz`, tras la
  autorización expresa del propietario para adelantar el inicio. Los anteriores
  no se incorporan automáticamente. Se identifican los pagos rendidos y el efectivo
  pendiente se arrastra; las transferencias no vinculadas a arqueos se muestran
  separadamente. Un pago reclasificado figura en el detalle de su arqueo.
- Métodos desconocidos requieren clasificación del prestamista. Las reversiones
  necesitan verificar el efectivo físico; el neto contable se presenta aparte.
  Para corregir una clasificación presentada se observa y vuelve a presentar el
  arqueo, conservando el pago y su auditoría; una reclasificación electrónica
  aporta cero al efectivo. Las incidencias posteriores a confirmación se registran
  sin modificar el arqueo ni compensar automáticamente.
- Las entregas parciales se acumulan en la misma rendición y el faltante requiere
  justificación e impide confirmar; el sobrante puede confirmarse sin observación.
  Desactivar o suspender revoca sesiones e incrementa la versión del token.
- **Validación técnica:** 123 pruebas backend en PostgreSQL aislado, pruebas de
  concurrencia y separación entre organizaciones, Ruff y mypy; migración de
  ida/vuelta/reaplicación y `alembic check`. Frontend: 18 pruebas completas y
  11 pruebas dirigidas posteriores, build y ESLint. Revisión móvil a 390 px con
  datos simulados sin desbordamiento en resumen y arqueos. El propietario aprobó
  la ampliación; el despliegue real continúa sujeto a autorización específica.
- Las tarjetas del dashboard del cobrador permiten consultar cobros vigentes o
  prestatarios atendidos del período, o abrir sus arqueos. Los detalles usan
  consultas actuales, por lo que pueden cambiar si se registran movimientos.
- Cada usuario puede cambiar su contraseña con su contraseña actual; el backend
  revoca todas las sesiones y solicita volver a ingresar.
- El propietario autorizó una simulación persistente en la organización local
  de prueba, incluyendo un pago previo de María. Se presentó con entrega cero,
  justificación de simulación y sin confirmar, ya que no hubo entrega física.
- **Límites:** la vista previa pagina la respuesta pero calcula los totales con todos
  los pagos pendientes; vigilar el rendimiento en carteras grandes. El saldo a
  favor continúa siendo global por prestatario según el motor existente.

### Fase 7 — Pagos, abonos, reversiones y condonaciones (completada)

- **Estado:** completada; validación final aprobada por el propietario.
- **Objetivo:** implementar el flujo financiero completo de pagos, allocations, excedentes, saldo a favor, reversiones y condonaciones.
- **Entregables implementados:** registro idempotente de pagos, distribución P-01-S1, confirmación de excedentes P-02, movimientos y aplicación confirmada de saldo a favor P-02-S2, reversiones P-04-S1, condonaciones P-03-S1, auditoría y reprogramación que conserva cuotas con movimientos.
- **Validación técnica:** 75 pruebas backend aprobadas, Ruff en archivos modificados, `mypy` y migraciones Alembic upgrade/downgrade/re-upgrade aprobadas.
- **Gate de salida:** cumplido con la aprobación del propietario.
- **Dependencias:** Fase 6, P-01-S1, P-02-S1/S2, P-03-S1 y P-04-S1.
- **Límites:** sin dashboard/reportes ni asignación de cobradores; enfocarse en el flujo financiero y sus invariantes.
- **Interfaz React:** implementada y aprobada por el propietario en la Fase 9.

### Fase 8 — Cobranzas y asignaciones

- **Estado:** completada; backend y validación técnica aprobados por el propietario el 2026-12-04.
- **Entregables:** asignaciones múltiples por préstamo, historial sin borrado físico, cola de cuotas del día/vencidas y control de pagos por asignación activa.
- **Validación técnica:** 78 pruebas backend aprobadas, Ruff en archivos modificados, `mypy` y upgrade/downgrade/re-upgrade Alembic aprobados.
- **Interfaz:** implementada y aprobada por el propietario en la Fase 9.
- **Detalle:** `docs/phase-8/README.md`.

### Fase 9 — Interfaz operativa

- **Estado:** completada y aprobada por el propietario el 2026-12-04.
- **Alcance previsto:** autenticación y navegación por rol, gestión de prestatarios y préstamos, pagos/ajustes financieros, asignaciones y cola de cobranzas mediante las APIs existentes.
- **Entregables:** login/sesión, vistas por rol, cola, cartera y detalle de préstamos, alta de prestatarios y préstamos, pagos, condonaciones, reversiones, saldo a favor y asignaciones de cobradores.
- **Validación técnica:** build TypeScript/Vite, pruebas frontend, ESLint y revisión visual responsive aprobados.
- **Ampliación posterior:** la UI permite editar y cambiar el estado de prestatarios y crear cuentas del portal; la reactivación de cuentas del portal continúa disponible solo por API.
- **Mejora de navegación:** búsqueda paginada de prestatarios por nombre, documento o teléfono, alta separada y cronograma de cuotas desplegable; sin cambios en reglas financieras ni permisos.
- **Portal del prestatario:** rediseño de inicio, préstamos, historial y cuenta aprobado por el propietario el 2026-12-06; reutiliza el cronograma efectivo y el detalle existente. La validación de integración HTTP completa con datos reales sigue pendiente. Ver límites y criterios de presentación en la documentación de fase 9.
- **Aprobación del ajuste de búsqueda:** el propietario aprobó el 2026-12-05 que la vista inicial no consulte ni muestre prestatarios hasta pulsar **Buscar**; un campo vacío muestra los registros visibles después de pulsar el botón.
- **Detalle:** `docs/phase-9/README.md`.

### Fase 10 — Dashboard y reportes

- **Estado:** completada y aprobada por el propietario el 2026-12-05.
- **Métricas aprobadas:** saldo pendiente de préstamos activos/atrasados; cuotas vencidas (cantidad y saldo); cuotas con vencimiento hoy (cantidad y saldo); recaudación neta del período (pagos recibidos menos reversiones aplicadas); monto condonado aplicado en el período, mostrado por separado.
- **Zona horaria:** `America/La_Paz`; los rangos de movimientos usan fechas locales inclusivas, convertidas a límites UTC para comparar timestamps.
- **Acceso actualizado:** dashboard y reportes generales exclusivos del prestamista;
  el cobrador utiliza su propio resumen, filtrado por quien registró cada pago.
  El admin de plataforma no accede a reportes financieros privados.
- **Implementación:** `GET /api/v1/reports/operations-dashboard` y panel React con filtros de período.
- **Ampliación de consulta:** desglose paginado de las cinco tarjetas con capturas temporales por usuario, asignaciones revalidadas y totales consistentes; las cuotas retenidas tras reprogramar se incluyen en la cartera.
- **Ampliación de Reportes:** implementados siete informes con vista previa y exportación Excel/PDF desde la misma captura; permisos revalidados, límite de 5.000 filas y caducidad de 10 minutos. Validación técnica realizada y aprobación del propietario recibida el 2026-12-06. El menú lateral utiliza iconos Lucide.
- **Mejora visual de dashboards:** iconos y acentos de color en las tarjetas del prestamista y del cobrador, conservando su distribución y acciones; aprobada por el propietario el 2026-12-06. Validación: ocho pruebas frontend dirigidas, ESLint y build aprobados; revisión en escritorio y móvil con datos simulados, sin desbordamiento horizontal.
- **Migración adicional:** `f912ba20cc01`; el corte usa saldos actuales y no reconstruye saldos históricos. Detalles, filtros y límites en la documentación de fase 10.
- **Requisito de actualización:** aplicar la migración `d0389b62a415`; las capturas caducan en 10 minutos y se limpian al crear otras. Consultar límites operativos en la documentación de fase 10.
- **Validación técnica:** 81 pruebas backend aprobadas, mypy/Ruff y build/lint/pruebas frontend aprobados; revisión visual responsive realizada.
- **Detalle:** `docs/phase-10/README.md`.

### Fase 11 — Endurecimiento y despliegue

- **Estado:** autorizada e iniciada el 2026-12-05; no desplegada.
- **Avance:** validación de configuración de producción antes de la API y las migraciones; guía de respaldos y preparación Render/Supabase.
- **Protección del login:** cinco intentos fallidos por correo, organización y dirección de conexión activan un bloqueo de 15 minutos. La migración `0e84c2d74b19` almacena contadores compartidos entre instancias; validados autenticación, concurrencia, migración y calidad en PostgreSQL aislado. Se requiere configuración confiable del proxy y protección adicional contra ataques distribuidos.
- **Cabeceras de API:** `no-store` y `nosniff` en respuestas normales, errores controlados y preflight CORS; descargas Excel y PDF verificadas. Los errores 500 no controlados requieren cobertura adicional en el proxy; no sustituye la protección contra XSS.
- **Administración de plataforma:** el panel `PLATFORM_ADMIN` muestra exclusivamente los totales de organizaciones registradas, activas, suspendidas y cuentas de prestamistas, sin consultas ni indicadores de prestatarios o información financiera. Administra organizaciones, cuentas de prestamistas y auditoría administrativa; suspende o reactiva sin eliminar registros y revoca tokens al suspender organizaciones. Las cuentas de prestamistas con roles adicionales se muestran sin revelar esos roles, pero no pueden gestionarse desde plataforma hasta revisar sus permisos. RLS está implementada y probada localmente y en staging con una base temporal descartable. En staging se creó un administrador y se comprobó el login y el bloqueo hasta cambiar su contraseña mediante el cliente de pruebas local. Falta el cambio de contraseña por el propietario y la validación previa a producción.
- **Registro de organizaciones:** formulario administrativo con datos del propietario, organización y acceso; migración `91d5b7f438a1` validada en PostgreSQL aislado. Requiere respaldo y aplicación de la migración antes de usarlo en una base existente.
- **Avance complementario de interfaz:** gestión de datos y estado del prestatario y creación de acceso al portal, conectadas a las APIs existentes. Pruebas frontend y revisión móvil con datos simulados aprobadas.
- **Seguridad de pruebas:** el backend crea una base temporal única en vez de eliminar la base configurada; validado con pruebas y PostgreSQL aislado con una base preexistente.
- **Política de respaldo elegida:** cada 7 días, retención de 30 días; aún sin automatización ni restauración de un respaldo operativo.
- **Restauración aislada:** el 2026-12-09 se respaldaron y restauraron datos sintéticos en PostgreSQL 16; se verificaron migraciones, recuentos, un abono parcial y permisos mediante el cliente de pruebas de la API. Las herramientas PostgreSQL 17 fallaron por `transaction_timeout`; la prueba pasó con herramientas 16.
- **Aislamiento y respaldo automatizados (2026-12-10, repetido 2026-12-12):** nueva matriz de aislamiento entre dos organizaciones en `backend/tests/test_isolation_matrix.py`; suite completa de **170 pruebas backend** aprobada, con 62 pruebas del conjunto de aislamiento/RBAC/reportes. El simulacro `scripts/backup_restore_drill.sh` aprobó **78 verificaciones** sobre 30 tablas, revisión `f4a2d9c6e381`, invariantes financieras, RLS, permisos del rol restringido y acceso por API. Tras agregar las políticas del viewer se repitió contra `c6a9d8e13f42`: **78/78**, 30 tablas, 52 segundos y limpieza de ambas bases y del dump confirmada. Detalle en `docs/phase-11/isolation-and-backup-validation.md`.
- **Aislamiento validado en staging (2026-12-12):** se migró una base temporal a `f4a2d9c6e381`, se cargaron datos sintéticos para dos organizaciones y el verificador reportó **78 verificaciones aprobadas, 0 fallas**, incluidas RLS y API con `kapita_app`. La base temporal se eliminó y se comprobó que la base principal y la obligación de cambio de contraseña del administrador no cambiaron. Origen y destino apuntaron a la misma base temporal: no se probó dump/restore en staging.
- **Validación inicial:** 90 pruebas backend aprobadas, Ruff y mypy; build, lint y prueba frontend aprobados.
- **Alcance demo (2026-12-12):** el propietario autorizó una demo pública exclusivamente con datos sintéticos, confirmó Supabase Free y fijó un objetivo RTO de hasta 4 horas. El plan de Render no está confirmado y el RTO no se ha probado. Render Free puede suspenderse por inactividad. Supabase Free no ofrece respaldos automáticos nativos; no se deben admitir datos reales hasta resolver respaldos y completar las revisiones previas.
- **Rol de demo LENDER_VIEWER:** la migración `c6a9d8e13f42` agrega políticas RLS restrictivas que bloquean INSERT/UPDATE/DELETE cuando la API establece `app.read_only=true`; el backend admite al viewer en endpoints de consulta y rechaza métodos HTTP de escritura. La interfaz separa el resumen, préstamos y prestatarios en una vista sin controles de modificación e indica que la instancia debe contener solo datos sintéticos. La suite backend completa y 28 pruebas PostgreSQL dirigidas, la suite frontend, build y ESLint aprobaron localmente. La migración se aplicó en staging el 2026-12-12; aún no existe un proyecto demo separado ni la cuenta y los datos sintéticos públicos.
- **Despliegue staging preparado (2026-12-12):** `render.yaml` define un único Web Service Docker que compila el frontend y lo sirve desde FastAPI; `docs/phase-11/render-staging-deploy.md` documenta el paso a paso contra Supabase staging con el único administrador. Staging se respaldó y migró a `c6a9d8e13f42`; conserva 1 admin y 0 organizaciones. El servicio único de Render fue creado y desplegado.
- **Reproducibilidad frontend (2026-12-12):** validada desde una copia limpia con `npm ci` y el `package-lock.json`, usando el Dockerfile de producción y Node 20.20.2. Build, ESLint y las **42 pruebas frontend** aprobaron; `npm audit` reportó 0 vulnerabilidades.
- **Render en un servicio (2026-12-12):** imagen Docker unificada preparada; FastAPI sirve el frontend y la API usa el mismo origen. Imagen y endpoints básicos verificados localmente, sin conexión a la base; falta despliegue y validación del login y aislamiento en el destino. El Blueprint ya apunta a un solo servicio Docker.
- **Configuración del prestamista (2026-12-12):** el propietario de una organización puede editar su nombre visible y cambiar su contraseña desde un módulo único. La API usa `GET/PATCH /api/v1/lenders/me` y la migración `e4b8c1a9d7f2` agrega la política RLS `tenant_owner_update` para limitar la edición a la propia organización y al rol `LENDER_OWNER`; el cambio queda auditado como `LENDER_RENAMED`. Las **179 pruebas backend**, 43 pruebas frontend, build, ESLint, Ruff, mypy y la migración de ida/vuelta/reaplicación aprobaron localmente. Staging sigue en `c6a9d8e13f42`; la migración debe aplicarse antes de desplegar esta versión.
- **Pendiente:** preparar las cuentas/datos sintéticos de demostración, definir RPO y almacenamiento, validar el objetivo RTO de 4 horas, completar controles técnicos y revisión legal, y obtener autorización específica para desplegar.
- **Detalle:** `docs/phase-11/README.md`.

## 5. Lo completado

### Fase 1 — Análisis y arquitectura
- Documentación funcional/técnica creada en `docs/phase-1/`.
- Decisiones principales P-01 a P-08 aprobadas.
- Subdecisiones P-01-S1 a P-08-S1 aprobadas e incorporadas.
- Modelo conceptual, flujos, RBAC, riesgos, ADR y preguntas abiertas documentados.
- Trabajos técnicos derivados identificados: T-01 a T-07.

### Fase 2 — Infraestructura base
- Estructura base: `backend/`, `frontend/`, `docs/`, `.env.example`, `docker-compose.yml`.
- Backend FastAPI esqueleto con health check: `GET /api/v1/health`.
- Configuración por entorno con `pydantic-settings`.
- Frontend React + TypeScript + Vite + Tailwind esqueleto.
- Calidad/pruebas base: `pytest`, `ruff`, `mypy`, `vitest`, Testing Library, ESLint, build TS.
- Dockerfiles y compose con PostgreSQL local, backend y frontend.
- Validación local reportada: pruebas/lint/typecheck/build pasaron en backend y frontend; Docker Compose completo pendiente de ejecución por el propietario, pero el gate fue validado/aprobado por el usuario.

### Fase 3 — Base de datos y migraciones
- Modelos SQLAlchemy 2 para 21 tablas del MVP, con UUID, timestamps UTC y `NUMERIC(14,2)`.
- Migración inicial Alembic aplicada, revertida y reaplicada correctamente en PostgreSQL 16 local.
- Constraints de integridad: montos no negativos, suma de componentes, invariantes de cuotas y saldo a favor.
- Índices de tenant, vencimientos, pagos, asignaciones y auditoría.
- Enums de dominio como `VARCHAR` con check (`native_enum=False`).
- Seed idempotente del catálogo de roles (5 roles).
- Bootstrap limitado al primer administrador de plataforma, sin promover cuentas existentes ni permitir altas concurrentes duplicadas.
- Pruebas de metadata: tablas esperadas, sin `FLOAT`, montos `NUMERIC(14,2)` e invariantes declaradas.
- Backend con migraciones y seed automáticos en desarrollo; en producción se ejecutan por separado antes de iniciar la API.
- Validación en contenedor: build de backend, migración automática y health check `{"status":"ok"}`.
- **Validación del propietario:** Fase 3 aprobada.

### Fase 4 — Autenticación y RBAC
- Auth propia en FastAPI con contraseñas Argon2id.
- Access tokens JWT y refresh tokens opacos con rotación, hash y detección de reutilización.
- Migración `2fac0d75553e`: `auth_sessions`, `lenders.slug`, `full_name`, `token_version` e índices de correo insensibles a mayúsculas.
- Login de tenant por `lender_slug`; login de admin plataforma sin slug.
- RBAC por rol, tenant, ownership y asignación activa.
- Endpoints de auth, gestión de tenants y cuentas; owners crean solo cobradores.
- Seed idempotente de roles y primer admin plataforma.
- Auditoría de autenticación y gestión de cuentas.
- Matriz técnica por endpoint en `docs/phase-4/rbac-technical-matrix.md`.
- Validación: 37 pruebas backend, `ruff`, `mypy`, migración downgrade/upgrade, build Docker y health check.
- **Validación del propietario:** Fase 4 aprobada.

### Fase 5 — Prestatarios y portal base
- CRUD de prestatarios con alcance por tenant, sin borrado físico.
- Documento de identidad único por prestamista, normalizado a mayúsculas.
- Provisionamiento de cuenta portal con rol `BORROWER` y vínculo `BorrowerPortalAccount`.
- Login de prestatario mediante `lender_slug`; acceso solo a su propio registro.
- Listado y consulta de cobradores limitados a prestatarios con asignación activa.
- Desactivación de prestatario con revocación de sesiones y bloqueo del portal.
- Administrador de plataforma sin acceso operativo a prestatarios.
- Migración `2cb564c21d57`: índice único `(lender_id, document_number)`.
- Auditoría de creación, actualización, cambio de estado y provisionamiento portal.
- Validación: 48 pruebas backend, `ruff`, `mypy`, migración downgrade/upgrade, build Docker y health check.
- **Validación del propietario:** aprobada; Fase 5 completada.

### Fase 6 — Motor financiero y préstamos
- Motor puro `FLAT_TOTAL_TERM` con `Decimal`, redondeo `ROUND_HALF_UP` y última cuota ajustada.
- Desglose exacto de capital e interés por cuota.
- Cronogramas deterministas para frecuencia diaria, semanal, quincenal, mensual y personalizada.
- Regla mensual de día ancla y calendario P-05 con traslado al siguiente día habilitado.
- Formalización inmediata con snapshot inmutable en `loan_original_terms`.
- Versionado de cronograma: nueva versión `VIGENTE` y anterior `HISTORICO`.
- Reprogramación con pagos/condonaciones habilitada en Fase 7: preserva cuotas hasta la última cuota con movimiento y recalcula las futuras.
- Endpoints de préstamos y de calendario por tenant.
- RBAC: owner crea/reprograma; owner, cobrador asignado y prestatario propio consultan; admin plataforma sin acceso.
- La fase cerró en `2cb564c21d57`; al cierre, la migración vigente era `4a00b6f93e2e` (Fase 7).
- Validación: 68 pruebas backend, `ruff`, `mypy`, build Docker y health check.
- **Validación del propietario:** aprobada; Fase 6 completada.

### Fase 7 — Pagos, abonos, reversiones y condonaciones
- Endpoints FastAPI para registrar/listar pagos, resolver excedentes, consultar/aplicar saldo a favor, condonar y revertir operaciones.
- Abonos proporcionales con `Decimal`; allocations originales conservadas y reversiones vinculadas.
- Excedentes sin confirmación se mantienen como crédito; aplicaciones posteriores requieren instrucción expresa o decisión del prestamista.
- Cobradores registran pagos y solicitan condonaciones/reversiones; solo el prestamista aprueba las solicitudes.
- Reversiones restauran las allocations originales y, si corresponde, revierten el crédito y deshacen sus aplicaciones confirmadas; no redistribuyen pagos posteriores.
- Reprogramación posterior a movimientos conserva las cuotas hasta la última cuota afectada y recalcula las pendientes posteriores, ancladas a la última fecha ajustada preservada.
- Migraciones `8d64f3bc1210` y `4a00b6f93e2e`: idempotencia de pagos y trazabilidad/restauración de movimientos de crédito.
- Validación técnica: **75 pruebas backend aprobadas**, Ruff en archivos modificados, `mypy` y upgrade/downgrade/re-upgrade de Alembic.
- **Validación del propietario:** aprobada; Fase 7 completada.
- **Interfaz:** implementada y aprobada por el propietario en la Fase 9.

### Fase 8 — Cobranzas y asignaciones
- Asignación de varios cobradores activos a un mismo préstamo; una pareja préstamo/cobrador no puede duplicarse mientras siga activa.
- El prestamista asigna y desasigna cobradores dentro de su tenant; el historial se conserva y cada cambio se audita.
- Cola con filtros `today`, `overdue` y `all`; usa vencimiento ajustado si existe, excluye cuotas liquidadas y préstamos cerrados/cancelados, y permite fijar `as_of` para consultas reproducibles.
- La cola del prestamista abarca su tenant; la del cobrador solo incluye préstamos asignados activamente a su usuario.
- Las operaciones de pago existentes comprueban la asignación activa; al desasignar, el cobrador pierde acceso a la consulta y al registro de pagos de ese préstamo.
- Migración `c18f4ab92d70`: índice único parcial contra asignaciones activas duplicadas.
- Validación técnica: **78 pruebas backend aprobadas**, Ruff en archivos modificados, `mypy` y upgrade/downgrade/re-upgrade de Alembic.
- **Aprobación:** la interfaz operativa fue aprobada por el propietario el 2026-12-04.

## 6. Decisiones clave aprobadas

### Principales
- **P-01:** Abonos parciales distribuidos proporcionalmente entre capital e interés pendientes.
- **P-02:** Excedentes no se aplican silenciosamente; confirmación para aplicar a cuotas siguientes o mantener saldo a favor.
- **P-03:** Condonación parcial/total con autorización del prestamista; cobrador solo solicita.
- **P-04:** Reversiones parciales/totales auditadas; sin eliminación física.
- **P-05:** Vencimiento en día no habilitado se traslada al siguiente día habilitado; conserva fechas original/ajustada y motivo.
- **P-06:** RBAC con separación de responsabilidades; backend como barrera de seguridad.
- **P-07:** Supabase como PostgreSQL gestionado; auth propia en FastAPI; sin conexión directa de React a DB.
- **P-08:** Diaria=1 día, semanal=7 desde inicio, quincenal=15 desde inicio, mensual=día ancla ajustado a fin de mes, personalizada=1-365.

### Subdecisiones
- **P-01-S1:** Redondeo determinista; segundo componente por diferencia; pruebas límite.
- **P-02-S1:** Cobrador confirma excedente solo con instrucción expresa del prestatario.
- **P-02-S2:** Saldo a favor como entidad independiente + movimientos; no expira; no consumo sin confirmación.
- **P-03-S1:** Estados cuota/préstamo definidos; pago+condonación => `LIQUIDADA_POR_CONDONACION`.
- **P-04-S1:** Reversión exacta por allocations originales; movimientos inversos; no redistribuir pagos posteriores.
- **P-05-S1:** Calendario Bolivia con feriados locales/excepciones manuales; sin API externa requerida.
- **P-06-S1:** RBAC + organización + propiedad + asignación; pruebas de acceso cruzado/UUID tampering.
- **P-07-S1:** Credenciales en servidor; RLS defensa adicional; Argon2id/equivalente; backups/restauración documentados.
- **P-08-S1:** Cambio post-formalización versiona cronograma; conserva histórico; no modifica cuotas pagadas.

### Decisiones técnicas Fase 4
- Login de usuarios de tenant mediante `lender_slug`; admin plataforma sin slug.
- Access token 30 min y refresh 14 días por defecto, configurables; refresh rotativo con detección de reuso.
- Contraseña mínima de 12 caracteres; resets administrativos sin correo en el MVP.
- Admin plataforma sin acceso excepcional a datos privados ni gestión de otros admins.
- Provisionamiento de cuentas borrower en Fase 5.
- Producción falla al arrancar si conserva el secreto JWT de desarrollo.
- Detalle completo en `docs/phase-4/README.md`.

### Decisiones técnicas Fase 5
- **Q-02 resuelta:** el cobrador solo ve prestatarios con asignación activa en algún préstamo; no ve historial completo ni prestatarios sin asignación.
- Prestatarios sin borrado físico; desactivación mediante `status = INACTIVE`.
- Documento único por `lender_id`, normalizado a mayúsculas e insensible a mayúsculas/minúsculas en la validación.
- Cuenta portal reutiliza `user_accounts`, `user_roles` y `borrower_portal_accounts`; login con `lender_slug`.
- Un portal por prestatario; correo único por tenant; solo el propietario provisiona.
- Desactivar un prestatario desactiva el portal, incrementa `token_version` y revoca sesiones; reactivar el prestatario no restaura el portal automáticamente.
- El prestatario solo accede a su propio registro; el admin de plataforma no accede a prestatarios.
- Detalle completo en `docs/phase-5/README.md`.

### Decisiones técnicas Fase 6
- Primera cuota: la cuota `n` vence `n` intervalos después de `start_date`.
- Cuota base con `ROUND_HALF_UP`; última cuota absorbe la diferencia. Si el importe es demasiado pequeño, se usa el piso para evitar cuotas negativas.
- El interés se reparte proporcionalmente al total de cada cuota y el capital es el remanente; las sumas deben ser exactas.
- Frecuencia mensual conserva el día ancla original y ajusta a fin de mes.
- Frecuencia personalizada: `interval_days` entre 1 y 365; plazo máximo 1.000 cuotas.
- Calendario: por defecto todos los días habilitados; regla del prestamista prevalece sobre global; no modifica cronogramas ya formalizados.
- Formalización inmediata con snapshot inmutable; no hay borradores en el MVP.
- Cambio de frecuencia crea nueva versión y conserva la anterior; desde Fase 7, las cuotas con movimientos se preservan y las futuras se recalculan.
- Cuotas y préstamos nacen `PENDIENTE` / `ACTIVO`; estados de pago y atraso se derivan en fases 7 y 8.
- Sin migración nueva: el esquema existente soporta la fase.
- Detalle completo en `docs/phase-6/README.md` y `docs/phase-6/financial-engine.md`.

## 7. Reglas de trabajo para agentes

- Trabajar solo en la fase solicitada/autorizada.
- Analizar antes de modificar.
- No inventar requisitos ni decisiones financieras ambiguas.
- No implementar lógica de negocio fuera de la fase autorizada.
- Mantener separación frontend/backend/base de datos.
- Centralizar reglas financieras en backend.
- Aplicar seguridad multi-prestamista desde el diseño.
- No usar `FLOAT` para dinero; usar `NUMERIC(14,2)` / `Decimal`.
- Pagos nunca se eliminan físicamente; correcciones por reversiones auditadas.
- Documentar decisiones y actualizar README/docs cuando corresponda.
- No avanzar de fase sin autorización explícita del propietario.

## 8. Referencias importantes

- `README.md` — estado general y arranque rápido.
- `docs/phase-1/README.md` — índice Fase 1.
- `docs/phase-1/business-rules.md` — reglas financieras y decisiones aprobadas.
- `docs/phase-1/data-model.md` — modelo conceptual.
- `docs/phase-1/rbac-matrix.md` — matriz RBAC.
- `docs/phase-1/open-questions.md` — decisiones aprobadas, T-01..T-07, preguntas residuales.
- `docs/phase-2/README.md` — infraestructura base implementada.
- `docs/phase-3/README.md` — base de datos, migraciones, constraints, índices y seeds.
- `docs/phase-4/README.md` — autenticación, sesiones, RBAC, endpoints y seguridad.
- `docs/phase-4/rbac-technical-matrix.md` — matriz técnica de permisos y pruebas.
- `docs/phase-5/README.md` — prestatarios, portal, aislamiento y decisiones.
- `docs/phase-6/README.md` — motor financiero, préstamos, cronogramas, calendario y decisiones.
- `docs/phase-6/financial-engine.md` — fórmulas, redondeo, frecuencias, calendario y vectores de prueba.
- `docs/phase-8/README.md` — asignaciones, cola de cobranzas y permisos.
- `docs/phase-9/README.md` — interfaz operativa, flujos y validación.
- `docs/phase-10/README.md` — dashboard, métricas, permisos y validación.
- `docs/phase-1/adrs/0001-initial-decisions.md` — ADR inicial.

## 9. Notas operativas

- `atomcredit/` existe en el workspace como **referencia conceptual de solo lectura**; no copiar código.
- La lógica backend de pagos, reversiones, saldo a favor y condonaciones está implementada; la interfaz operativa correspondiente está en la Fase 9.
- PostgreSQL local del contenedor usa actualmente el puerto **55432** porque el puerto 5432 del host está ocupado; `POSTGRES_PORT` permite configurarlo.
- `JWT_SECRET_KEY` debe ser fuerte y distinto del valor de desarrollo; en producción el backend falla si se conserva el valor inseguro.
- La migración head local es **`e4b8c1a9d7f2`**. Staging está en
  **`c6a9d8e13f42`** y debe actualizarse antes de desplegar la configuración del
  prestamista. Staging se respaldó con `pg_dump` y migró el 2026-12-12
  conservando su único admin.
- Fases 7, 8, 9 y 10 aprobadas por el propietario. Fase 11 autorizada y en desarrollo; el despliegue real requiere autorización específica.