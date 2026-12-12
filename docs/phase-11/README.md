# Fase 11 — Endurecimiento y despliegue

## Estado

Autorizada e iniciada el 2026-12-05. El entorno de **staging** fue desplegado en Render con solo el administrador de plataforma y datos sintéticos; no hay despliegue de producción ni datos reales. No se ha probado la restauración de un respaldo operativo. El 2026-12-10 se ejecutaron localmente la matriz de aislamiento entre organizaciones y un simulacro automatizado de respaldo/restauración con 78 verificaciones aprobadas. El 2026-12-12 se validó el aislamiento en staging mediante una base temporal eliminada al terminar; no se hizo allí un dump/restore. Ese mismo día se respaldó con `pg_dump` y se migró staging a `c6a9d8e13f42`, conservando su único admin. La migración local `e4b8c1a9d7f2` agrega la configuración del prestamista y está pendiente de aplicar en staging. Siguen pendientes los controles y decisiones previos a producción. Ver [Validación de aislamiento y respaldo](isolation-and-backup-validation.md).

## Protecciones implementadas

Con `APP_ENV=production` o `APP_ENV=prod`, la API y el entrypoint rechazan la clave JWT de desarrollo, `APP_DEBUG=true`, `DATABASE_ECHO=true`, y orígenes CORS vacíos, locales, con comodines o que no sean orígenes HTTPS. No verifica la entropía de la clave: debe generarse de forma segura. En producción, el entrypoint no ejecuta migraciones ni seed; son pasos administrativos separados.

En desarrollo no se aplican estas restricciones. Las credenciales de bootstrap
son opcionales, pero deben proporcionarse el correo y la contraseña juntos.
El proceso crea solo el primer administrador de plataforma: rechaza crear otro
o promover una cuenta existente. Una repetición con el mismo administrador no
modifica su contraseña ni su estado; las altas concurrentes se serializan en
la base de datos. Gestionar administradores adicionales requiere otro
procedimiento administrativo autorizado, no este bootstrap.

Las pruebas de integración crean una base PostgreSQL temporal de nombre único y solo eliminan la base que crearon; ya no eliminan la base indicada en `TEST_DATABASE_URL`. Debe usarse un servidor exclusivo para pruebas. Una interrupción abrupta puede dejar la base temporal sin limpiar.

## Cabeceras de respuestas

Las respuestas normales de la API, los errores controlados y las solicitudes
CORS preliminares incluyen `Cache-Control: no-store` y
`X-Content-Type-Options: nosniff`. Las descargas conservan estas cabeceras.
Un error `500` no controlado se genera fuera de este middleware y no las
incluye; el proxy de despliegue debe cubrir también sus propias respuestas y
esos errores. Esta medida no protege contra XSS ni reemplaza HTTPS o la gestión
segura de sesiones. No modifica la caché del frontend estático.

## Panel de administración de plataforma

El rol existente `PLATFORM_ADMIN` dispone de un panel independiente con
cuatro indicadores obtenidos de la base: organizaciones registradas, activas,
suspendidas y cuentas de prestamistas. También administra organizaciones,
cuentas de prestamistas y auditoría de sus acciones administrativas.
Las consultas se autorizan en el backend; los demás roles no pueden acceder a
estos indicadores ni a la auditoría global. La lista de organizaciones y la
auditoría están paginadas. La consulta de cuentas sigue usando el listado
existente sin paginación.

El administrador no puede consultar prestatarios, sus cuentas ni información
financiera mediante los endpoints operativos; tampoco se incluyen recuentos de
prestatarios o préstamos en el panel o en la lista de organizaciones. La
auditoría solo muestra acciones administrativas permitidas sobre organizaciones
y cuentas exclusivas de prestamistas, sin imágenes anteriores o posteriores.
Las cuentas de prestamistas con otros roles se cuentan y aparecen en la lista,
pero solo se muestra su rol de prestamista y no se permite cambiar su estado o
contraseña desde plataforma, para evitar afectar otros accesos. Esos casos
requieren revisión administrativa.

El panel reutiliza las operaciones de suspensión y reactivación de
organizaciones y cuentas. No ofrece eliminación. La suspensión de una
organización invalida las sesiones de sus usuarios sin modificar préstamos.
El panel no introduce un nuevo rol ni crea una cuenta inicial.

En **Organizaciones**, el administrador puede registrar el nombre completo,
CI, fecha de nacimiento y dirección del prestamista, el nombre de la
organización y los datos de acceso de su propietario. El identificador de
organización se sugiere desde el nombre y puede editarse; debe comunicarse al
prestamista para iniciar sesión. La contraseña se entrega por un medio seguro.
El cambio obligatorio al primer acceso no se aplica actualmente a los
propietarios de organizaciones.

La migración `91d5b7f438a1` añade `lender_owner_profiles` para los datos
personales del propietario. Respaldar la base antes de aplicarla; revertirla
elimina estos datos. Los clientes anteriores pueden seguir creando
organizaciones sin esos tres datos, pero el formulario nuevo los exige. Se han
añadido políticas RLS para esta tabla y las demás tablas de la aplicación.

RLS utiliza el rol restringido `kapita_app` y un contexto autenticado por
transacción. Las migraciones y el seed requieren una conexión privilegiada
separada, que no debe utilizar la API. Las pruebas locales cubren aislamiento
entre organizaciones y denegación de datos financieros al superadministrador.
Las migraciones RLS se aplicaron en staging y se verificó el rol restringido.
El 2026-12-12 también se comprobó el aislamiento entre dos organizaciones con
datos sintéticos en una base temporal de staging, que se eliminó al finalizar.
La base principal, la cuenta del administrador y la contraseña de `kapita_app`
no se modificaron. Ver [RLS](../rls.md) y [Validación de aislamiento y
respaldo](isolation-and-backup-validation.md).

## Configuración del prestamista

El propietario de una organización (`LENDER_OWNER`) tiene un módulo **Configuración**
que reúne dos acciones:

- Editar el nombre visible de su organización. El identificador `slug` usado en el
  login se muestra como dato de solo lectura y no cambia.
- Cambiar su contraseña con la contraseña actual. Al guardar se revocan todas sus
  sesiones y debe ingresar nuevamente.

La API expone `GET` y `PATCH /api/v1/lenders/me`. El endpoint no acepta un
`lender_id` del cliente: toma la organización del token autenticado. La migración
`e4b8c1a9d7f2` agrega la política RLS `tenant_owner_update`, que solo permite
actualizar la fila del propio `lender_id` cuando el contexto es de organización y
el rol es `LENDER_OWNER`. Cobradores, cuentas de solo lectura, administradores de
plataforma y otras organizaciones no pueden usar este módulo. El cambio de nombre
se registra en `audit_events` como `LENDER_RENAMED`.

La migración está validada localmente, pero **staging sigue en
`c6a9d8e13f42`**: aplicarla antes de desplegar esta versión.

## Rol de demostración de solo lectura

Se agregó el rol `LENDER_VIEWER` para la demo pública con datos exclusivamente
sintéticos. Puede consultar el resumen, los préstamos y los prestatarios de su
organización; la interfaz dedicada no ofrece operaciones de escritura y señala
que la instancia debe contener únicamente datos sintéticos. El backend limita al rol a métodos seguros y la
migración `c6a9d8e13f42` agrega políticas RLS restrictivas para denegar
INSERT/UPDATE/DELETE con `app.read_only=true`.

La migración y el flujo de consulta pasaron 28 pruebas dirigidas con PostgreSQL
local aislado. La interfaz se validó desde una instalación limpia con `npm ci`
y el lockfile, usando el Dockerfile de producción con Node 20.20.2: build,
ESLint y 42 pruebas aprobaron; `npm audit` reportó 0 vulnerabilidades. Esta
migración se aplicó en staging el 2026-12-12, previo respaldo lógico verificado,
tras lo cual staging quedó en `c6a9d8e13f42` con su único administrador y sin
organizaciones. Aún no se ha creado una cuenta viewer ni una semilla de datos
sintéticos, y no se ha desplegado la interfaz.

### Validación local de aislamiento y respaldo (2026-12-10)

La suite incorpora `backend/tests/test_isolation_matrix.py`, que usa dos
organizaciones y prueba con identificadores ajenos los endpoints de prestatarios,
préstamos, pagos, condonaciones, reversiones, asignaciones, calendario, reportes,
portal y administración de usuarios. La suite completa aprobó **170 pruebas** en
PostgreSQL aislado; 62 de ellas cubren aislamiento, RBAC, autorización, arqueos,
cobranzas y reportes. Ruff y mypy también aprobaron.

El simulacro `scripts/backup_restore_drill.sh` crea una base origen descartable,
la migra, siembra datos con la capa de servicios real, genera un respaldo custom,
lo restaura en una base aislada y verifica revisión Alembic, 30 tablas,
invariantes financieras, RLS, permisos del rol restringido y acceso por API.
El 2026-12-10 aprobó **78 verificaciones, 0 fallas, en 28 segundos**. Se repitió
el 2026-12-12 después de endurecer la limpieza de bases temporales: **78
verificaciones, 0 fallas, en 39 segundos**; se confirmó la eliminación de
ambas bases. Después de agregar el viewer se volvió a ejecutar con la revisión
`c6a9d8e13f42`: **78 verificaciones, 0 fallas, 30 tablas, en 52 segundos**;
también se confirmó la eliminación de las bases y del dump. El detalle, los
comandos y los límites están en
[Validación de aislamiento y respaldo](isolation-and-backup-validation.md).

Este resultado es local. No reemplaza la restauración de un respaldo operativo.

En el entorno local, con respaldo confirmado y autorización del propietario,
se aplicaron las migraciones `0e84c2d74b19` y `91d5b7f438a1` y se verificó
`alembic check`. El contenedor en ejecución recibió temporalmente los archivos
de migración: antes de **recrearlo**, reconstruir la imagen para incluirlos,
por ejemplo con `POSTGRES_PORT=15432 docker compose up -d --build` si ese sigue
siendo el puerto local. No se ha actualizado producción.

La migración `f4a2d9c6e381` añade el estado de cambio obligatorio de contraseña.
Los administradores de plataforma creados por bootstrap deben cambiar su
contraseña antes de acceder a la aplicación. La API solo permite consultar la
identidad, cambiar la contraseña, renovar o cerrar la sesión hasta completar el
cambio; el cambio revoca las sesiones y exige iniciar sesión nuevamente. El seed
no modifica la contraseña ni el estado de cuentas ya existentes. La migración
conserva las cuentas existentes sin obligarlas a cambiar su contraseña.
Esta migración se aplicó también en Supabase staging. Allí se creó un único
administrador y se verificaron mediante la API el login, la obligación de cambiar
la contraseña antes de entrar al panel y la revocación del token de refresco.
La prueba se realizó con el cliente de pruebas local conectado a staging, no
con una aplicación desplegada. Falta que el propietario cambie la contraseña
temporal y se verifique el acceso posterior.

**No está listo para producción con datos reales:** siguen pendientes el cambio
de contraseña del administrador de staging, resolver y restaurar respaldos
operativos, definir el RPO y verificar el objetivo RTO de 4 horas. La demo
autorizada debe usar solo datos sintéticos.

## Límite de intentos de login

Después de cinco credenciales incorrectas dentro de una ventana de 15 minutos
para la misma combinación de correo, organización y dirección de conexión, el
login bloquea esa combinación durante otros 15 minutos. El quinto intento
incorrecto devuelve `401`; los siguientes
devuelven `429` con `Retry-After`. Un login correcto antes del bloqueo elimina
los fallos acumulados. Las cuentas inexistentes siguen las mismas reglas.

La migración `0e84c2d74b19` crea contadores temporales en PostgreSQL. Un bloqueo
transaccional serializa intentos simultáneos de la misma combinación entre
instancias que compartan base de datos y clave JWT; los tiempos usan el reloj de
PostgreSQL. La tabla guarda un HMAC de la combinación, no la contraseña ni la
dirección en texto claro. Al rotar `JWT_SECRET_KEY` se reinician los límites
anteriores. Cada login limpia hasta 100 registros vencidos; si no hay logins,
los vencidos permanecen hasta el siguiente.

La protección siempre está activa en producción. Docker Compose la activa por
defecto; para ejecución directa en desarrollo, aplicar la migración y configurar
`LOGIN_RATE_LIMIT_ENABLED=true`. Nunca confiar en encabezados de IP enviados por
el cliente: el servidor debe aceptar datos de proxy solo de proxies confiables.
Sin esa configuración, varios usuarios pueden compartir el límite de un proxy.
El límite no bloquea ataques distribuidos ni intentos contra muchos correos;
requiere protección complementaria en el proxy y monitoreo.

## Preparación de Render y Supabase

Esta es una guía de preparación, no un despliegue realizado. Requiere un repositorio conectado a Render, un proyecto PostgreSQL, acceso administrativo, revisión legal en Bolivia y autorización específica del propietario. El repo incluye `render.yaml` y una guía paso a paso para staging con solo el administrador en [Despliegue de staging](render-staging-deploy.md).

### Servicio único con Docker

Para servir frontend y API desde un solo Web Service, crear manualmente en
Render un servicio **Docker** conectado al repositorio, con la raíz del
repositorio como directorio y `Dockerfile` como ruta del Dockerfile. Elegir el
plan Free solo para una demo no crítica. La imagen compila el frontend con
`VITE_API_BASE_URL=/api/v1`, sirve sus archivos desde FastAPI y escucha en
`$PORT`. No definir un comando de inicio que reemplace el de la imagen.

Variables del servicio:

| Variable | Valor |
|---|---|
| `APP_ENV` | `production` |
| `APP_DEBUG` | `false` |
| `DATABASE_ECHO` | `false` |
| `LOGIN_RATE_LIMIT_ENABLED` | `true` |
| `DATABASE_URL` | URI TLS del rol restringido `kapita_app`, no la URI administradora |
| `JWT_SECRET_KEY` | Secreto único y aleatorio de al menos 32 caracteres |
| `CORS_ORIGINS` | URL HTTPS exacta del propio servicio, sin barra final |

Render proporciona `PORT`; `FRONTEND_DIST_DIR` viene configurada en la imagen.
No se necesita `VITE_API_BASE_URL` en el panel para esta imagen: se fija al
compilar. La validación de producción aún exige un origen HTTPS en
`CORS_ORIGINS`, incluso cuando frontend y API comparten dominio.

Ejecutar migraciones y seed por separado antes de usar una base nueva: el
arranque de producción no los ejecuta. No poner `MIGRATION_DATABASE_URL` ni
credenciales administrativas en el servicio permanente. La demo pública exige
una base independiente con datos sintéticos y una cuenta viewer; no apuntarla
al staging existente.

La imagen se verificó localmente con `/`, un recurso JS y
`/api/v1/health`, sin conectarse a una base. Esto no valida login, RLS ni
despliegue en Render. El `render.yaml` ya describe **un único** Web Service
Docker: no sincronizar blueprints antiguos de dos servicios ni eliminar
servicios existentes sin revisar su uso.

### Alcance de la demo pública

El 2026-12-12 el propietario autorizó avanzar con una demo pública que use solo
datos sintéticos; no se deben cargar prestatarios, préstamos ni credenciales
reales. El objetivo declarado es RTO de hasta 4 horas, todavía sin prueba de
recuperación en Render/Supabase. El propietario confirmó Supabase Free; el plan
de Render aún no está confirmado.

Render advierte que sus instancias Free no son apropiadas para aplicaciones de
producción: el Web Service se suspende tras 15 minutos sin tráfico y tarda
alrededor de un minuto en reactivarse. Se admite solo como demo no crítica con
datos sintéticos, sin garantía del RTO. Antes de configurar servicios en el
panel, confirmar explícitamente el plan Free para evitar crear recursos con
costo. Nunca apuntar el servicio demo a la base de staging ni a producción.

Alternativa opcional con dos servicios separados:

1. Preparar una base de datos de pruebas independiente; obtener su conexión PostgreSQL de Supabase con TLS y credenciales de acceso apropiadas. Usar `postgresql+psycopg://` en `DATABASE_URL`. No publicar contraseñas en código ni enviarlas por chat.
2. Ejecutar por separado las migraciones y el seed con `MIGRATION_DATABASE_URL` y las credenciales de administrador únicamente durante el bootstrap, tras verificar el destino y un respaldo apropiado. Retirar esas credenciales después. Preparar un Web Service con directorio raíz `backend`, Python 3.12 y build `pip install .`. Configurar el inicio como `sh entrypoint.sh uvicorn app.main:app --host 0.0.0.0 --port "$PORT"`. En producción el entrypoint no aplica migraciones ni seed.
3. Configurar como variables privadas del servicio `APP_ENV=production`, `APP_DEBUG=false`, `DATABASE_ECHO=false`, `DATABASE_URL` del rol restringido, `JWT_SECRET_KEY` único y aleatorio de al menos 32 caracteres, y `CORS_ORIGINS` con los orígenes HTTPS exactos del frontend, separados por comas y sin `/` final. No poner la conexión propietaria ni credenciales de bootstrap en el servicio de API permanente.
4. Preparar un Static Site de Render con directorio raíz `frontend`, build `npm ci && npm run build` y directorio publicado `dist`. Configurar `VITE_API_BASE_URL` **antes del build** como la URL HTTPS pública de la API seguida de `/api/v1`. Las variables `VITE_*` son públicas en el navegador; nunca contienen secretos.
5. En un entorno de pruebas, comprobar HTTPS, `GET /api/v1/health`, login, permisos por rol, aislamiento de tenants, operaciones y reportes. Health solo confirma que responde el proceso; no comprueba disponibilidad de la base ni integridad financiera.

Referencias: [Render FastAPI](https://render.com/docs/deploy-fastapi), [Render Static Sites](https://render.com/docs/static-sites) y [respaldos Supabase](https://supabase.com/docs/guides/platform/backups).

## Respaldo y restauración

La política previamente elegida fue respaldar cada 7 días y conservarlos 30 días; eso puede implicar perder hasta 7 días de operaciones desde el último respaldo exitoso. El 2026-12-12 el propietario confirmó Supabase Free y preferencia por respaldos nativos, y autorizó una demo pública solo con datos sintéticos. Supabase Free no ofrece respaldos automáticos nativos. El RTO declarado para la demo es de hasta 4 horas, pero no se ha probado.

Según la [documentación vigente de Supabase](https://supabase.com/docs/guides/platform/backups), los respaldos automáticos diarios están disponibles en planes Pro, Team y Enterprise, con retenciones de 7, 14 y hasta 30 días, respectivamente. El plan Free requiere exportaciones regulares propias. Las copias nativas tampoco contienen las contraseñas de roles personalizados ni los objetos binarios de Storage. Antes de aceptar datos reales se debe cambiar a un plan que cumpla la retención aprobada o autorizar y probar una copia externa cifrada.

El simulacro local `scripts/backup_restore_drill.sh` automatiza la creación de datos sintéticos, el dump, la restauración y la verificación. El 2026-12-10 aprobó 78 verificaciones en 28 segundos sobre 30 tablas, incluida la revisión `f4a2d9c6e381`, invariantes financieras, RLS y acceso por API. Es una prueba repetible del procedimiento, no un respaldo operativo ni una automatización programada. Ver [Validación de aislamiento y respaldo](isolation-and-backup-validation.md).

Los respaldos contienen datos sensibles: almacenarlos cifrados fuera del servidor, limitar accesos y verificar su integridad. Un archivo generado no demuestra que pueda restaurarse.

Procedimiento orientativo para la base de Kapita con herramientas PostgreSQL compatibles con la versión del servidor. Se recomienda usar `pg_dump` y `pg_restore` de la misma versión mayor que el servidor; en una prueba, herramientas 17 generaron un `SET transaction_timeout` rechazado por PostgreSQL 16:

1. Configurar en el equipo de operación servicios libpq `kapita_source` y `kapita_restore`, con credenciales en un mecanismo protegido como `.pgpass` (permisos `0600`). El destino debe ser una base **vacía y aislada**, nunca producción. No colocar credenciales en el comando, repositorio o logs.
2. Crear un respaldo lógico en ubicación privada:

   ```bash
   umask 077
   pg_dump --format=custom --no-owner --no-acl \
     --dbname='service=kapita_source' --file=kapita-backup.dump
   pg_restore --list kapita-backup.dump
   ```

3. Restaurar únicamente en la base aislada ya creada:

   ```bash
   pg_restore --exit-on-error --no-owner --no-acl \
     --dbname='service=kapita_restore' kapita-backup.dump
   ```

4. Verificar versión Alembic, recuentos, saldos financieros, auditoría y acceso por rol usando una instancia de pruebas conectada al destino. Registrar fecha, resultado y duración; custodiar o eliminar la copia de prueba según la política aprobada. El archivo y el destino requieren protección equivalente a producción.

El procedimiento anterior usa `--no-acl`, por lo que **no restaura los `GRANT`
del rol de ejecución**. Después de restaurar hay que reaplicar los permisos de
`kapita_app` o ejecutar el paso de permisos correspondiente; de lo contrario la
API no podrá leer las tablas. El simulacro local conserva las ACL (usa
`--no-owner` sin `--no-acl`) para verificar la restauración completa.

El dump lógico anterior no respalda roles globales ni sus contraseñas; documentar y probar su recreación por separado. Para Supabase comprobar las limitaciones y permisos del proyecto y las herramientas compatibles; la documentación oficial indica que los planes gratuitos deben exportar regularmente y conservar copias externas. La disponibilidad y retención de respaldos del proveedor dependen del plan.

## Pendientes antes de producción

- La demo pública solo puede usar datos sintéticos. Supabase Free no ofrece copias nativas automáticas; no usar datos reales sin cambiar de plan o autorizar, configurar y probar copias externas.
- Verificar que la demo cumple el objetivo RTO de 4 horas; Render Free no ofrece garantía de ese objetivo.
- Definir RPO y almacenamiento de copias; verificar el objetivo RTO de 4 horas; configurar el respaldo cada 7 días con retención de 30 días y ejecutar la restauración del respaldo **operativo** en un destino aislado antes de habilitar datos reales.
- Aplicar protección adicional contra ataques distribuidos, evaluar protección ante XSS y gestión de sesiones: actualmente los tokens se almacenan en `sessionStorage`.
- Completar revisión de seguridad, manejo de secretos, monitoreo, alertas, recuperación y dependencias.
- Confirmar configuración de TLS, permisos de base, restricciones de red, plan y límites de Render/Supabase.
- Obtener revisión legal y autorización explícita antes de desplegar o usar información real.

Como ampliación de interfaz, se habilitó la edición y cambio de estado de prestatarios y la creación de cuentas del portal. La reactivación de una cuenta de portal requiere por ahora la API de usuarios. Ver [Fase 9](../phase-9/README.md).

## Validación inicial

- 90 pruebas backend aprobadas; Ruff y mypy aprobados.
- Pruebas frontend, ESLint y build aprobados.
- El entrypoint detuvo el arranque antes de migraciones con la clave JWT de desarrollo en producción.
- Seguridad de la base de pruebas: 13 pruebas de configuración/fixture aprobadas; en PostgreSQL aislado, dos pruebas de integración aprobaron, una base preexistente conservó sus datos y se eliminó la base temporal.
- Límite de login: 38 pruebas de autenticación, configuración, metadata y límite aprobadas en PostgreSQL aislado; tras el último ajuste se repitieron las 7 pruebas específicas. Ruff, mypy, migración de ida/vuelta/reaplicación y `alembic check` aprobados.
- Cabeceras de seguridad: 8 pruebas de health y reportes aprobadas en PostgreSQL aislado, incluidas exportaciones Excel y PDF; Ruff y mypy aprobados. Se confirmó que un `500` no controlado no recibe estas cabeceras.
- Panel de plataforma: 17 pruebas backend de panel, RBAC y autorización aprobadas
  en PostgreSQL aislado; 11 pruebas frontend dirigidas, build, ESLint, Ruff y
  mypy aprobados. Revisión visual en escritorio y móvil con datos simulados;
  sin desbordamiento horizontal en las pantallas revisadas.
- Registro de organizaciones: 17 pruebas backend de registro y RBAC en PostgreSQL
  aislado; migración aplicada, revertida y reaplicada, `alembic check`, Ruff y
  mypy aprobados. 12 pruebas frontend dirigidas, build y ESLint aprobados.
- Restricción de plataforma: 21 pruebas backend de panel, RBAC y autorización
  aprobadas en PostgreSQL aislado; 13 pruebas frontend dirigidas, build, ESLint,
  Ruff y mypy aprobados. Las pruebas no sustituyen la validación futura de RLS.
- El 2026-12-09 se creó y restauró un respaldo lógico en PostgreSQL 16 aislado con datos sintéticos, utilizando `pg_dump` y `pg_restore` 16. Se verificaron la versión Alembic, recuentos de préstamos, pagos, distribuciones de pago y auditoría, un abono parcial y su saldo, así como acceso del propietario y aislamiento entre prestatarios mediante el cliente de pruebas de la API. Una primera restauración con herramientas 17 falló por `transaction_timeout`; se verificó que el destino seguía vacío y se repitió con herramientas 16.
- El 2026-12-10 se añadió `backend/tests/test_isolation_matrix.py` (8 pruebas de extremo a extremo entre dos organizaciones) y se aprobó la suite completa: **170 pruebas backend**, Ruff y mypy. El conjunto de aislamiento, RBAC, autorización, arqueos, cobranzas y reportes suma 62 pruebas.
- El 2026-12-10 se automatizó el simulacro con `scripts/backup_restore_drill.sh` y se aprobaron **78 verificaciones**: 30 tablas, revisión `f4a2d9c6e381`, invariantes financieras, RLS, permisos del rol restringido y acceso por API. Duración: 28 segundos.
- El simulacro no verifica el respaldo programado, el almacenamiento externo, el RPO/RTO, un respaldo operativo ni el despliegue real. Sigue pendiente restaurar el respaldo operativo; la validación de aislamiento en staging se documenta en `docs/phase-11/isolation-and-backup-validation.md`.
