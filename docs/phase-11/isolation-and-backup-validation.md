# Validación de aislamiento y respaldo — 2026-12-10

Esta validación cubre las dos brechas que faltaban para considerar el MVP listo
para un despliegue controlado: aislamiento entre organizaciones y restauración de
un respaldo. Se ejecutó **localmente** sobre PostgreSQL 16 y el stack de Docker
Compose. No sustituye la validación en staging ni la restauración de un respaldo
operativo.

## 1. Aislamiento entre organizaciones

### Pruebas añadidas

`backend/tests/test_isolation_matrix.py` contiene 8 pruebas que usan dos
organizaciones independientes y prueban cada identificador de la organización B
con la sesión de la organización A (y viceversa):

- Prestatarios: lectura, edición, cuenta del portal, saldo a favor y aplicación
  de crédito.
- Préstamos: detalle, cronograma, cambio de frecuencia, pagos, condonaciones y
  asignaciones de cobradores.
- Pagos: detalle, solicitud de reversión y decisiones de reversión/condonación.
- Calendario: excepciones locales y su eliminación.
- Reportes: capturas descargables y exportación XLSX.
- Portal del prestatario: solo su propio registro, préstamo y pago.
- Cobrador: solo préstamos con asignación activa, sin acceso a otra organización.
- Administrador de plataforma: sin acceso a endpoints operativos.
- Dashboard: la recaudación de cada organización no mezcla importes.

Las pruebas existentes de RLS, RBAC, autorización, arqueos, cobranzas y reportes
siguen ejecutándose en la misma suite.

### Comando

```bash
cd backend
TEST_DATABASE_URL='postgresql+psycopg://appcredito:appcredito@localhost:15432/appcredito_test' \
  .venv/bin/pytest -p no:warnings
```

### Resultado

- **170 pruebas aprobadas** en PostgreSQL aislado (162 previas + 8 nuevas).
- **62 pruebas** corresponden al conjunto de aislamiento, RBAC, autorización,
  arqueos, cobranzas y reportes.
- `test_rls.py` verifica directamente en SQL que el rol `kapita_app` no ve datos
  sin contexto, que cada organización solo ve sus filas, que el cobrador solo ve
  préstamos asignados, que el prestatario solo ve su registro, que el
  administrador de plataforma no lee datos financieros y que la auditoría es
  solo de inserción.
- `ruff check .` y `mypy app` aprobados.

### Límite

El aislamiento se verificó en PostgreSQL 16 local con el rol restringido y
políticas RLS reales. La comprobación de staging se documenta a continuación.

### Validación en Supabase staging (2026-12-12)

Se creó una base temporal única en el proyecto de staging, se aplicaron las
migraciones hasta `f4a2d9c6e381`, se sembraron datos sintéticos para dos
organizaciones y se ejecutó el verificador con el rol restringido `kapita_app`.
El simulacro reportó **78 verificaciones aprobadas y 0 fallas**, incluyendo las
comprobaciones de RLS y de acceso por API entre organizaciones.

La URL de origen y la de restauración apuntaron intencionalmente a la misma base
temporal: esto permitió ejecutar la matriz funcional sin hacer un dump/restore
en Supabase. Por tanto, el número de verificaciones reportado no demuestra que
un respaldo de staging pueda restaurarse. No se modificaron la base principal,
los datos del administrador ni la contraseña global de `kapita_app`. Se confirmó
que la base temporal se eliminó y que la revisión, los recuentos principales y
el requisito de cambio de contraseña del administrador de staging permanecieron
sin cambios.

Esta ejecución valida el aislamiento con el PostgreSQL gestionado de staging,
pero no es un despliegue en Render, no prueba un respaldo operativo y no autoriza
el uso de datos reales.

### Respaldo y migración de staging (2026-12-12)

Antes de aplicar la migración pendiente se generó un respaldo lógico con
`pg_dump` 17.12 (formato custom, sin propietario ni ACL) contra PostgreSQL
17.12: **471 KB, 789 entradas verificadas** con `pg_restore --list`. Luego se
aplicó `alembic upgrade head` y staging quedó en `c6a9d8e13f42`.

Verificación posterior: 90 políticas restrictivas del viewer, función
`kapita_read_only` presente, 1 administrador (`must_change_password=true`),
0 organizaciones, 0 prestatarios, 0 préstamos y 0 pagos. El rol `kapita_app`
conectó con `sslmode=require` y, sin contexto RLS, no vio usuarios ni préstamos.
Una prueba de login contra staging con la aplicación real respondió `200`; el
panel de plataforma respondió `403` por el cambio de contraseña pendiente, como
se espera. El respaldo se conservó fuera del repositorio.

## 2. Simulacro de respaldo y restauración

### Automatización añadida

- `scripts/backup_restore_drill.sh`: orquesta el simulacro completo.
- `backend/scripts/drill_seed.py`: crea datos sintéticos con la capa de servicios
  real (dos organizaciones, préstamos, cuotas, pagos, allocations, saldo a favor,
  portal, asignación y auditoría).
- `backend/scripts/drill_verify.py`: compara origen y restauración y valida RLS y
  la API contra la base restaurada.

El simulacro:

1. Crea una base origen y una base destino descartables.
2. Aplica todas las migraciones Alembic a la base origen.
3. Siembra datos sintéticos con la lógica real de la aplicación.
4. Genera un respaldo lógico con `pg_dump` en formato custom.
5. Restaura en la base destino aislada con `pg_restore`.
6. Verifica revisión Alembic, recuentos, invariantes financieras, RLS, permisos
   del rol restringido y acceso autenticado por API.

Ambas bases se eliminan al terminar. La base de desarrollo no se toca. Para
conservar las bases y el archivo ante una falla:

```bash
KEEP_DRILL_DB=1 ./scripts/backup_restore_drill.sh
```

### Comando

```bash
cd /home/junior/AppCredito
./scripts/backup_restore_drill.sh
```

Requiere los servicios `db` y `backend` de Docker Compose en ejecución. Usa las
herramientas PostgreSQL 16 incluidas en el contenedor de base de datos, evitando
la incompatibilidad observada con herramientas 17 y PostgreSQL 16.

### Resultado del 2026-12-10

- **78 verificaciones aprobadas, 0 fallas.**
- **30 tablas** comparadas entre origen y restauración.
- Revisión Alembic restaurada: **`f4a2d9c6e381`**.
- Respaldo custom de aproximadamente **172 KiB**.
- Duración total: **28 segundos**.
- Repetido el 2026-12-12 tras hacer explícitos los errores de limpieza:
  **78 verificaciones aprobadas, 0 fallas**, 30 tablas, 175.905 bytes y
  39 segundos. Se comprobó que las dos bases temporales se eliminaron.
- Repetido el 2026-12-12 después de agregar las políticas del viewer:
  migración y restauración en `c6a9d8e13f42`, **78 verificaciones aprobadas,
  0 fallas**, 30 tablas, 215.558 bytes y 52 segundos. Se confirmó que las bases
  temporales y el dump se eliminaron.
- Datos verificados:
  - préstamo de Bs 1.000 al 15 % con 24 cuotas e interés de Bs 150;
  - pago de Bs 100 en la organización norte y Bs 20 en la sur;
  - saldo a favor de Bs 52,08 en la organización norte;
  - 24 cuotas, cuenta portal, asignación activa y eventos de auditoría;
  - invariantes de capital/interés, cuotas, allocations y movimientos de crédito.
- Seguridad verificada en la restauración:
  - el rol de ejecución es `kapita_app`, sin `SUPERUSER` ni `BYPASSRLS`;
  - sin contexto RLS no se ven prestatarios ni préstamos;
  - cada organización ve solo sus filas y no puede leer las de la otra;
  - el administrador de plataforma no ve datos financieros;
  - `kapita_app` conserva `SELECT` y no tiene `TRUNCATE`.
- API verificada contra la restauración:
  - login de propietario, prestatario y administrador;
  - lectura del propio préstamo, pago y prestatario;
  - rechazo con `404` de identificadores de la otra organización;
  - dashboard con la recaudación correcta por organización;
  - panel de plataforma disponible y endpoints operativos denegados.

### Nota sobre permisos

El simulacro usa `pg_dump --no-owner` y `pg_restore --no-owner` **conservando
las ACL**. Así se restauran los permisos del rol `kapita_app` y las políticas
RLS. Si un procedimiento operativo usa `--no-acl`, después de restaurar debe
reaplicar los `GRANT` del rol de ejecución o ejecutar el paso de permisos
correspondiente; de lo contrario la API no podrá leer las tablas.

### Límites

Este simulacro **no** verifica:

- un respaldo operativo real ni almacenamiento externo;
- la automatización cada 7 días ni la retención de 30 días;
- los objetivos RPO/RTO ni el tiempo de recuperación;
- Supabase staging, Render ni el despliegue real;
- roles globales y contraseñas fuera de la base (el dump lógico no los incluye).

## 3. Pendientes para producción

1. Configurar el respaldo automático cada 7 días con retención de 30 días en
   almacenamiento cifrado y externo, y definir RPO/RTO.
2. Restaurar el respaldo **operativo** en una base aislada y registrar fecha,
   resultado, duración y verificaciones.
3. Completar el cambio de contraseña del administrador de staging, la revisión
   de seguridad, la revisión legal en Bolivia y la autorización expresa de
   despliegue.

Hasta completar esos puntos, la Fase 11 sigue **en desarrollo** y el MVP no debe
usarse con datos reales.
