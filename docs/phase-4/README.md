# Fase 4 — Autenticación y RBAC

## Estado

- **Fase:** 4 — Autenticación y RBAC
- **Estado:** completada y validada por el propietario
- **Gate:** matriz RBAC implementada y probada → **cumplido y validado** (37 pruebas aprobadas)
- **Migración:** `backend/alembic/versions/2fac0d75553e_auth_and_rbac.py`

## Objetivo

Implementar identidad, sesiones, roles y aislamiento multi-prestamista en FastAPI, sin incorporar todavía lógica financiera de préstamos o pagos.

## Alcance implementado

### Autenticación y sesiones

- Contraseñas con **Argon2id** (`argon2-cffi`).
- Access tokens **JWT** firmados, con expiración y `token_version`.
- Refresh tokens opacos, aleatorios y almacenados solo como hash SHA-256.
- Rotación de refresh tokens y detección de reutilización de tokens revocados.
- Sesiones revocables en PostgreSQL (`auth_sessions`).
- Cambio de contraseña y resets administrativos que invalidan todos los tokens.
- Login de administrador de plataforma sin `lender_slug`.
- Login de usuarios de tenant con `lender_slug` explícito.
- Auditoría de login, fallos de login, logout, cambios de contraseña y gestión de cuentas.

### RBAC y aislamiento

- Contexto autenticado resuelto desde base de datos en cada petición.
- Roles obtenidos de `user_roles`; el tenant se obtiene de `user_accounts.lender_id`, nunca del body.
- Dependencias `PlatformAdmin`, `LenderOwner`, `AccountManager` y `Authenticated`.
- Helpers reutilizables para:
  - aislamiento por `lender_id`;
  - acceso de cobrador solo a préstamos con asignación activa;
  - acceso de prestatario solo a su `BorrowerPortalAccount`.
- Respuestas `404` para recursos fuera del tenant, evitando revelar existencia.
- Administrador de plataforma sin acceso automático a carteras o datos financieros privados.

### Gestión de cuentas

- Creación de tenant + primer propietario por administrador de plataforma.
- Creación de cobradores por propietario.
- Listado de cuentas con alcance por rol/tenant.
- Activación, desactivación y suspensión de cuentas.
- Resets administrativos de contraseña.
- Suspensión de tenant con revocación de sesiones e invalidación de los tokens
  de acceso de sus usuarios; la reactivación requiere iniciar sesión de nuevo.
  Los préstamos y demás datos financieros no se modifican.
- Seed idempotente del catálogo de roles y del primer administrador de plataforma.

## Endpoints implementados

| Método | Endpoint | Acceso | Regla principal |
|---|---|---|---|
| `POST` | `/api/v1/auth/login` | Público | Credenciales + `lender_slug` para usuarios de tenant |
| `POST` | `/api/v1/auth/refresh` | Público con refresh token | Rotación y detección de reuso |
| `POST` | `/api/v1/auth/logout` | Público con refresh token | Revocación idempotente |
| `GET` | `/api/v1/auth/me` | Autenticado | Identidad, roles y lender actuales |
| `POST` | `/api/v1/auth/change-password` | Autenticado | Solo la propia cuenta; invalida sesiones |
| `POST` | `/api/v1/lenders` | `PLATFORM_ADMIN` | Crea tenant + propietario |
| `GET` | `/api/v1/lenders` | `PLATFORM_ADMIN` | Solo metadatos de tenants |
| `GET` | `/api/v1/lenders/{id}/owner` | `PLATFORM_ADMIN` | Datos de contacto del propietario, incluido el celular |
| `PATCH` | `/api/v1/lenders/{id}/status` | `PLATFORM_ADMIN` | Revoca sesiones si desactiva |
| `POST` | `/api/v1/users` | `LENDER_OWNER` | Solo crea `COLLECTOR` en su tenant |
| `GET` | `/api/v1/users` | Admin u owner | Owner limitado a su tenant |
| `PATCH` | `/api/v1/users/{id}/status` | Admin u owner | Tenant y rol del objetivo verificados |
| `POST` | `/api/v1/users/{id}/reset-password` | Admin u owner | Tenant y rol del objetivo verificados |

La matriz técnica completa está en [rbac-technical-matrix.md](rbac-technical-matrix.md).

## Decisiones técnicas

- **D4-01 — Auth propia:** FastAPI valida credenciales y emite tokens; React no usa Supabase Auth ni conexión directa a DB.
- **D4-02 — Login por tenant:** `lender_slug` distingue cuentas con el mismo correo en tenants distintos. Admin plataforma usa login sin slug.
- **D4-03 — Tokens:** access JWT por defecto 30 minutos; refresh opaco por defecto 14 días. Ambos configurables por entorno.
- **D4-04 — Rotación:** cada refresh emite un token nuevo; reutilizar uno revocado revoca la familia de sesiones.
- **D4-05 — Contraseñas:** mínimo 12 caracteres, máximo 128, Argon2id. Los resets inválidos invalidan access y refresh tokens.
- **D4-06 — Entrega inicial:** cuentas creadas por administradores con contraseña temporal definida por ellos. No hay auto-registro ni correo de recuperación en el MVP.
- **D4-07 — Recuperación:** propietario resetea cobradores; admin plataforma resetea propietarios. Cada usuario cambia su propia contraseña desde `/auth/change-password`.
- **D4-08 — Soporte plataforma:** no se implementa acceso excepcional a datos privados. Cualquier soporte futuro requiere política temporal y auditada.
- **D4-09 — Provisionamiento borrower:** la creación del vínculo `BorrowerPortalAccount` queda para Fase 5.
- **D4-10 — Semántica HTTP:** `401` para autenticación inválida, `403` para permiso insuficiente, `404` para recursos inexistentes o fuera del tenant.
- **D4-11 — Correos:** almacenamiento en minúsculas e índices únicos `lower(email)` por lender y para admin plataforma.
- **D4-12 — Secretos:** `JWT_SECRET_KEY` mínimo 32 caracteres; el servicio falla al arrancar en producción si conserva el valor de desarrollo.

## Modelo de datos añadido

### `auth_sessions`

- `id`, `user_id`, `refresh_token_hash`, `expires_at`.
- `revoked_at`, `last_used_at`, `user_agent`, `ip_address`, `created_at`.
- Índice único por hash y por `(user_id, revoked_at)`.

### Cambios en tablas existentes

- `lenders.slug`: identificador único y estable para login de tenant.
- `user_accounts.full_name`: nombre mostrable.
- `user_accounts.token_version`: versión usada para invalidar access tokens tras reset/cambio.
- Índices únicos de correo insensibles a mayúsculas/minúsculas.

## Arranque y bootstrap

### 1. Configurar entorno

En `.env`:

```dotenv
JWT_SECRET_KEY=un-secreto-largo-y-aleatorio-de-al-menos-32-caracteres
PLATFORM_ADMIN_EMAIL=admin@example.com
PLATFORM_ADMIN_PASSWORD=una-contrasena-larga
PLATFORM_ADMIN_FULL_NAME=Administrador de plataforma
```

El entrypoint ejecuta `alembic upgrade head` y `python -m app.db.seed` antes de iniciar la API. El seed:

- crea los cinco roles si faltan, incluido `LENDER_VIEWER` para demos sintéticas de solo consulta;
- crea el admin plataforma solo si el correo no existe;
- no sobrescribe la contraseña de una cuenta existente.

### 2. Levantar servicios

```bash
cp .env.example .env
docker compose up --build
```

### 3. Login del admin plataforma

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"una-contrasena-larga"}'
```

### 4. Login de un owner/collector

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"owner@example.com","password":"...","lender_slug":"prestamo-norte"}'
```

## Comandos de desarrollo

Desde `backend/`:

```bash
# Aplicar migraciones
alembic upgrade head

# Revertir y reaplicar
alembic downgrade base
alembic upgrade head

# Seed idempotente
python -m app.db.seed

# Pruebas (requiere PostgreSQL de integración)
pytest

# Calidad
ruff check .
mypy app
```

Para pruebas de integración:

```bash
TEST_DATABASE_URL='postgresql+psycopg://appcredito:appcredito@localhost:5433/appcredito_test' pytest
```

La URL indica el servidor y las credenciales de un PostgreSQL exclusivo para pruebas; la base indicada en la URL no se elimina ni se usa para los datos de pruebas. Cada ejecución crea una base temporal con nombre único y la elimina al finalizar; el usuario necesita permiso `CREATEDB`. No apuntar a producción. Si el proceso termina bruscamente puede quedar una base temporal.

Si PostgreSQL no está disponible, las pruebas de integración se omiten con un mensaje explícito; las pruebas de metadata y health continúan ejecutándose. Comprobar siempre el número de pruebas omitidas.

## Validación ejecutada

- `alembic downgrade base` + `alembic upgrade head` → OK.
- Migración head: `2fac0d75553e`.
- Seed de roles y admin plataforma → idempotente.
- `pytest` → **37 pruebas aprobadas**.
- `ruff check .` → OK.
- `mypy app` → OK.
- `docker compose build backend` → OK.
- Backend en contenedor aplicó migraciones/seeds y respondió `GET /api/v1/health`.
- OpenAPI expone 10 rutas / 12 operaciones de auth/lenders/users.

## Pruebas de seguridad cubiertas

- Login válido e inválido, usuario desconocido y cuenta inactiva.
- Token manipulado y token de acceso invalidado por versión.
- Rotación de refresh y reutilización detectada.
- Logout y revocación de sesiones.
- Cambio/reset de contraseña invalida sesiones previas.
- Owner no puede crear owners ni admins.
- Collector/borrower no pueden gestionar cuentas.
- Admin plataforma no puede crear cobradores directamente.
- Acceso cruzado entre tenants y UUID tampering devuelven `404`.
- Owner no puede modificar su propio estado.
- Admin no puede administrar a otro admin plataforma.
- Suspensión de tenant bloquea acceso y refresco.
- Correos duplicados con distinta capitalización son rechazados.
- Borrower solo accede a su registro vinculado.
- Collector solo accede a préstamos con asignación activa.

## Fuera de alcance / pendiente

- Interfaz de login y administración en React.
- Endpoints de prestatarios, préstamos, cuotas, pagos y reportes.
- Auto-registro, MFA y recuperación por correo.
- Rate limiting y bloqueo temporal por intentos fallidos.
- Limpieza programada de sesiones expiradas.
- RLS como defensa adicional.
- Política formal de soporte excepcional del admin plataforma.

## Criterio de salida

El gate se cumple con la matriz RBAC implementada y las pruebas de seguridad aprobadas. **Fase 4 aprobada por el propietario.** La Fase 5 — Prestatarios y portal base fue autorizada y completada posteriormente.
