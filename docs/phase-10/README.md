# Fase 10 — Dashboard y reportes

## Alcance aprobado

El propietario autorizó la Fase 10 el 2026-12-05 y confirmó las métricas de Q-03 y la zona horaria de Q-06:

1. **Saldo activo por cobrar:** suma de capital e interés pendientes de las cuotas efectivas en préstamos `ACTIVO` o `ATRASADO`.
2. **Vencido:** cantidad y saldo de cuotas pendientes cuyo vencimiento efectivo (fecha ajustada si existe) es anterior al corte.
3. **Vence hoy:** cantidad y saldo de cuotas pendientes cuyo vencimiento efectivo coincide con la fecha de corte.
4. **Recaudado neto del período:** pagos por fecha de recepción menos reversiones aplicadas durante el período. Incluye pagos recibidos aunque parte del dinero se mantenga como saldo a favor; un excedente no se presenta como deuda pagada.
5. **Condonado del período:** importe de condonaciones aplicadas durante el período, mostrado por separado y nunca sumado a la recaudación.

Todos los importes son BOB. Los períodos se interpretan con la zona `America/La_Paz`; se convierten a límites UTC para comparar timestamps. Por defecto, el informe muestra el mes local hasta la fecha de corte actual. Para un período personalizado se deben enviar ambas fechas, inclusivas.

## Acceso y aislamiento

Endpoint autenticado `GET /api/v1/reports/operations-dashboard`:

| Rol | Datos visibles |
|---|---|
| Prestamista | Préstamos de su tenant |
| Cobrador | Sin acceso al dashboard financiero general; dispone de su propio resumen de cobros |
| Administrador de plataforma | Sin acceso a métricas financieras privadas |
| Prestatario | No accede a este agregado; conserva el portal con información propia |

El backend restringe estos endpoints al prestamista, no solo la UI. Las métricas de cartera usan únicamente préstamos vigentes y la versión más reciente de cada número de cuota, incluyendo cuotas retenidas al reprogramar.

Parámetros opcionales:

- `start_date=YYYY-MM-DD` y `end_date=YYYY-MM-DD`: deben enviarse juntos; inicio no puede superar fin.
- `as_of=YYYY-MM-DD`: corte para cartera, vencidas y cuotas del día; por defecto es la fecha local de Bolivia.

El frontend ofrece filtros de período y muestra por separado cartera, vencimientos, recaudación neta y condonaciones.

## Desglose de indicadores

Cada tarjeta abre un panel accesible con los registros, el total capturado y páginas de 25 elementos. `POST /api/v1/reports/operations-dashboard/snapshots` recibe `metric` (`active`, `overdue`, `today`, `cash` o `condoned`), `start_date`, `end_date` y `as_of`. `GET /api/v1/reports/operations-dashboard/snapshots/{snapshot_id}?page=1` consulta las páginas. Se requiere aplicar la migración Alembic `d0389b62a415`.

La captura se genera en una transacción de lectura repetible y fija filas y total durante 10 minutos. Al abrir el detalle se actualiza la tarjeta con ese total, que puede diferir del resumen cargado antes si hubo movimientos entretanto. Las asignaciones actuales se comprueban al leer cada página: si cambia el alcance, se devuelve 409; al vencer la captura, 410. Las capturas vencidas se eliminan al crear una nueva; si no se crean nuevas, permanecen almacenadas hasta entonces. En instalaciones de gran volumen se debe supervisar el espacio y planificar limpieza programada.

El vencimiento usa la fecha efectiva y el saldo actual: elegir un corte anterior no reconstruye saldos históricos. El detalle de recaudación presenta pagos positivos y reversiones negativas por separado, incluso cuando el pago original ocurrió fuera del período; las asignaciones de cada reversión corresponden a sus movimientos inversos. Las condonaciones permanecen separadas.

## Módulo Reportes descargables

El menú **Reportes** permite al prestamista generar una vista previa paginada y descargar esa misma captura en XLSX o PDF, sin duplicar los historiales operativos. Las capturas son individuales, inmutables y caducan a los 10 minutos. Al vencer devuelven 410. Se eliminan las capturas vencidas al crear una nueva. La captura está limitada a **5.000 filas**: si se supera, se rechaza íntegramente con 413 y se deben ajustar los filtros.

| Informe | Alcance y total | Filtros |
|---|---|---|
| Cartera | Saldo pendiente de préstamos activos y atrasados, con capital e interés; misma regla que el dashboard. | Estado, préstamo y corte informativo. |
| Préstamos | Préstamos formalizados en el período; total de capital contratado. | Fecha de formalización, estado y préstamo. |
| Cuotas | Cuotas efectivas, incluidas las retenidas al reprogramar; total de saldo pendiente. | Vencimiento efectivo, estado de cuota y préstamo. |
| Recaudación | Pagos recibidos menos reversiones aplicadas en el período; total neto. | Fecha del movimiento y préstamo. |
| Morosidad | Cuotas con saldo vencidas antes del corte en préstamos activos o atrasados; total vencido. | Corte, estado del préstamo y préstamo. |
| Prestatarios | Prestatarios visibles, incluidos los sin préstamo para el prestamista; sin total monetario. | Estado. |
| Condonaciones | Condonaciones aplicadas en el período; total condonado separado de la recaudación. | Fecha de aplicación y préstamo. |

Las fechas de período son inclusivas y los timestamps se interpretan en `America/La_Paz`. Los saldos son actuales: el corte clasifica los vencimientos pero **no reconstruye saldos históricos**. El corte de cartera es informativo y no cambia su saldo actual. Los filtros adicionales o una captura creada en otro momento pueden producir totales diferentes al dashboard.

`POST /api/v1/reports/snapshots` recibe `report_type`, `start_date`, `end_date`, `as_of` y opcionalmente `loan_id` y `status`; `GET /api/v1/reports/snapshots/{id}?page=1` devuelve páginas de 25 filas y `GET /api/v1/reports/snapshots/{id}/export?format=xlsx|pdf` descarga el archivo completo mediante autenticación. Los archivos incluyen metadatos, filtros y totales. Los importes se calculan con `Decimal`; los textos en Excel se guardan como texto, no como fórmulas.

El alcance se revalida en el backend antes de cada lectura y descarga. Cobradores, administrador de plataforma y prestatarios no acceden a reportes generales. La migración `f912ba20cc01` amplía las capturas existentes para permitir prestatarios sin préstamo; al revertirla se eliminan únicamente las capturas de informes descargables, no los datos operativos.

## Validación

- Suite completa backend: **81 pruebas aprobadas**.
- Ruff en los archivos nuevos/modificados y mypy sobre la aplicación: aprobados.
- Frontend: build TypeScript/Vite, ESLint y prueba de login, filtros de período, acceso al dashboard, cola y registro de pago aprobados.
- Revisión visual en escritorio y móvil; se corrigió el ancho intrínseco de navegación móvil para evitar desbordamiento horizontal.
- La ampliación de detalle se validó con PostgreSQL aislado, migración de ida/vuelta y pruebas de interfaz; reutiliza saldos y eventos financieros existentes.
- Reportes descargables: 103 pruebas backend en PostgreSQL aislado; pruebas de 5.000 filas y rechazo de 5.001, contenido XLSX/PDF, permisos, caducidad y reprogramación; Ruff y mypy aprobados. Frontend: 15 pruebas, ESLint, TypeScript y build; revisión móvil y escritorio con datos simulados. Migración de ida/vuelta/reaplicación validada.

## Límites

- No incluye exportación CSV, dashboards personalizados ni comparativas/gráficos históricos.
- El cobrador utiliza su resumen e historial propios, no los reportes generales.

La Fase 10 fue aprobada por el propietario el 2026-12-05. La Fase 11 está autorizada y en desarrollo; el despliegue real requiere autorización específica.

La ampliación de reportes descargables fue aprobada por el propietario el 2026-12-06.
