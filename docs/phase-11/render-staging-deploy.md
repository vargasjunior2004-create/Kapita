# Despliegue de staging en un solo servicio (Render + Supabase)

Guía operativa para desplegar el MVP en **un único Web Service Docker**:
FastAPI sirve la API y el frontend React compilado en el mismo origen, contra el
proyecto **Supabase staging** existente, con **solo el administrador de
plataforma** y datos sintéticos. No usar datos reales.

> Estado 2026-12-12: staging respaldado y migrado a `c6a9d8e13f42`; el servicio
> único de Render fue creado y desplegado. La migración `e4b8c1a9d7f2`
> (configuración del prestamista) está validada localmente y pendiente de aplicar
> en staging antes de desplegar esta versión.

## 0. Estado de staging

| Elemento | Estado |
|---|---|
| PostgreSQL | 17.12 |
| Migración Alembic | `c6a9d8e13f42` en staging; `e4b8c1a9d7f2` pendiente |
| Cuentas | 1 administrador de plataforma (`must_change_password=true`) |
| Organizaciones / prestatarios / préstamos / pagos | 0 |
| Rol `kapita_app` | `NOSUPERUSER`, `NOBYPASSRLS`, login habilitado |
| Respaldo previo a la migración | `pg_dump` custom verificado (789 entradas) |

Staging **no** es una demo pública. La URL se comparte solo con quien deba
probar el MVP.

## 1. Conexiones de Supabase

En Supabase → **Connect** → **Session pooler** (puerto `5432`):

```text
# Runtime de la API: rol restringido
postgresql+psycopg://kapita_app.<REF>:<CLAVE_APP>@aws-...pooler.supabase.com:5432/postgres?sslmode=require

# Administración (solo migraciones/bootstrap; no va a Render)
postgresql+psycopg://postgres.<REF>:<CLAVE>@aws-...pooler.supabase.com:5432/postgres?sslmode=require
```

En Render usar **`sslmode=require`** y **no** copiar `sslrootcert=/home/...`,
porque esa ruta no existe en el contenedor. En local se puede usar
`verify-full` con el certificado descargado.

## 2. Migración y datos

Ya ejecutado en staging para `c6a9d8e13f42`. Antes de desplegar la configuración
del prestamista, aplicar la migración nueva:

```bash
cd backend
MIGRATION_DATABASE_URL='postgresql+psycopg://postgres.<REF>:<CLAVE>@...:5432/postgres?sslmode=require' \
  .venv/bin/alembic upgrade head
```

Esto agrega la política RLS `tenant_owner_update` (`e4b8c1a9d7f2`). No requiere
cargar datos ni recrear el administrador.

Staging ya tiene el único administrador y no tiene organizaciones. No hace falta
ejecutar el seed. Si se quisiera recrear el admin en una base nueva:

```bash
cd backend
APP_ENV=development \
MIGRATION_DATABASE_URL='postgresql+psycopg://postgres.<REF>:<CLAVE>@...:5432/postgres?sslmode=require' \
PLATFORM_ADMIN_EMAIL='<correo-admin>' \
PLATFORM_ADMIN_PASSWORD='<clave-inicial-fuerte>' \
PLATFORM_ADMIN_FULL_NAME='Administrador' \
  .venv/bin/python -m app.db.seed
```

El administrador debe cambiar la contraseña en el primer inicio de sesión.

## 3. Un solo Web Service

El repo incluye:

- `render.yaml`: un único servicio `kapita-staging` con runtime Docker.
- `Dockerfile` en la raíz: etapa Node que compila el frontend y etapa Python
  3.12 que ejecuta FastAPI.

La imagen:

1. Compila React con `VITE_API_BASE_URL=/api/v1` (mismo origen).
2. Copia `frontend/dist` a `/app/frontend`.
3. Define `FRONTEND_DIST_DIR=/app/frontend`.
4. FastAPI responde:
   - `/` y archivos estáticos → frontend compilado.
   - `/api/v1/...` → API.

No hay Static Site separado ni se configura `VITE_API_BASE_URL` en el panel.
Render inyecta `PORT`; el `CMD` de la imagen lo usa.

El servicio `kapita-staging` ya fue creado con runtime Docker. Para desplegar una
versión nueva:

1. Hacer commit y push de los cambios.
2. Aplicar la migración pendiente (sección 2) antes de habilitar la función nueva.
3. Render redespliega automáticamente (`autoDeploy`) o usar **Manual Deploy**.

La URL es `https://kapita-staging.onrender.com` (el nombre puede variar si ya
estaba ocupado).

## 4. Variables de entorno del servicio

En `kapita-staging`:

| Variable | Valor |
|---|---|
| `APP_ENV` | `production` |
| `APP_DEBUG` | `false` |
| `DATABASE_ECHO` | `false` |
| `LOGIN_RATE_LIMIT_ENABLED` | `true` |
| `DATABASE_URL` | URI de `kapita_app` con `?sslmode=require` |
| `JWT_SECRET_KEY` | Generada por Render (`generateValue`) |
| `CORS_ORIGINS` | URL HTTPS del propio servicio, sin barra final |

No configurar `MIGRATION_DATABASE_URL` ni credenciales administrativas en el
servicio. La validación de producción exige `CORS_ORIGINS` HTTPS aunque el
frontend y la API compartan dominio.

## 5. Verificar

```bash
curl -i https://kapita-staging.onrender.com/api/v1/health
# 200 {"status":"ok"}

curl -I https://kapita-staging.onrender.com/
# 200 text/html
```

En el navegador:

- La página carga en la misma URL de la API, sin errores de CORS.
- Login del administrador de plataforma (sin `lender_slug`).
- Cambio de contraseña obligatorio en el primer acceso.
- El panel muestra los totales de organizaciones (en staging: cero).
- Si se necesitan datos sintéticos, crear una organización desde el panel con
  datos inventados, nunca reales.

## 6. Límites y seguridad

- **Solo datos sintéticos.** No cargar prestatarios, préstamos, pagos ni
  credenciales reales en staging.
- **Solo admin.** No publicar el correo/contraseña. Para una demo pública
  abierta hace falta otro proyecto y un usuario `LENDER_VIEWER` de solo lectura.
- **Render Free** suspende el servicio tras 15 minutos sin tráfico y tarda
  alrededor de un minuto en reactivarse. No garantiza el RTO de 4 horas.
- **Supabase Free** no tiene respaldos automáticos nativos y puede pausar el
  proyecto por inactividad. No sirve para datos reales.
- El health check solo confirma que el proceso responde; no valida la base ni
  las invariantes financieras.
- `.env.supabase` contiene credenciales reales y está ignorado por Git. Nunca
  debe commitearse ni copiarse a Render. Si esas contraseñas se compartieron
  fuera de un gestor de secretos, rotarlas en Supabase.
