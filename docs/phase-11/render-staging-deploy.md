# Despliegue de staging en Render + Supabase

Guía operativa para desplegar el MVP contra el proyecto **Supabase staging**
existente, con **solo la cuenta de administrador de plataforma** y datos
sintéticos. No usar datos reales.

> Estado 2026-12-12: staging respaldado y migrado a `c6a9d8e13f42`; los
> servicios de Render todavía no se crearon.

## 0. Estado de staging

| Elemento | Estado |
|---|---|
| PostgreSQL | 17.12 |
| Migración Alembic | `c6a9d8e13f42` (head) |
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

Ya ejecutado en staging:

```bash
cd backend
MIGRATION_DATABASE_URL='postgresql+psycopg://postgres.<REF>:<CLAVE>@...:5432/postgres?sslmode=require' \
  .venv/bin/alembic upgrade head
```

El staging ya tiene el único administrador. No hace falta ejecutar el seed ni
crear organizaciones. Si se quisiera recrear el admin en una base nueva:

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

## 3. Crear los servicios en Render

El repo incluye `render.yaml` con dos servicios:

| Servicio | Tipo | Directorio | Comando |
|---|---|---|---|
| `kapita-staging-api` | Web (Python) | `backend` | `sh entrypoint.sh uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| `kapita-staging-web` | Static Site | `frontend` | `npm ci && npm run build` |

Pasos:

1. Hacer commit y push de `render.yaml`.
2. Render Dashboard → **New** → **Blueprint** → seleccionar el repo.
3. Confirmar plan **Free** y aplicar.
4. Render asignará las URLs:
   - API: `https://kapita-staging-api.onrender.com`
   - Web: `https://kapita-staging-web.onrender.com`
   Los nombres pueden variar si ya están ocupados.

## 4. Variables de entorno

En `kapita-staging-api`:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | URI del rol `kapita_app` con `?sslmode=require` |
| `CORS_ORIGINS` | URL HTTPS del frontend, sin barra final |
| `JWT_SECRET_KEY` | Generada por Render (`generateValue`) |
| `APP_ENV` | `production` |
| `APP_DEBUG` / `DATABASE_ECHO` | `false` |
| `LOGIN_RATE_LIMIT_ENABLED` | `true` |

En `kapita-staging-web`:

| Variable | Valor |
|---|---|
| `VITE_API_BASE_URL` | `https://kapita-staging-api.onrender.com/api/v1` |

`VITE_API_BASE_URL` se usa **en tiempo de build**: después de cambiarla hay que
volver a desplegar el Static Site.

Orden recomendado:

1. Aplicar el blueprint.
2. Copiar la URL del frontend y configurar `CORS_ORIGINS` en el backend.
3. Configurar `DATABASE_URL` en el backend.
4. Copiar la URL de la API y configurar `VITE_API_BASE_URL` en el frontend.
5. Redeploy del frontend.

## 5. Verificar

```bash
curl -i https://kapita-staging-api.onrender.com/api/v1/health
# 200 {"status":"ok"}
```

En el navegador:

- La página carga sin errores de CORS.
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
