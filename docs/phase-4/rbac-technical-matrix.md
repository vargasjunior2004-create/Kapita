# Matriz RBAC técnica — Fase 4

## 1. Contexto de autorización

Cada petición autenticada resuelve:

1. Identidad desde el access token (`sub`).
2. Usuario activo desde `user_accounts`.
3. Versión de token (`token_version`).
4. Roles válidos para el contexto de `user_accounts.lender_id`.
5. Estado del lender cuando aplica.

El `lender_id` nunca se acepta como identidad confiable del cliente. Los filtros por query solo pueden reducir el alcance de un administrador; no amplían el alcance de un owner.

## 2. Endpoints

| Endpoint | Autenticación | Roles permitidos | Tenant / propiedad | Auditoría |
|---|---|---|---|---|
| `GET /health` | No | Público | Ninguna | No |
| `POST /auth/login` | Credenciales | Público | Admin sin slug; tenant con slug | `AUTH_LOGIN`, `AUTH_LOGIN_FAILED` |
| `POST /auth/refresh` | Refresh token | Público con token | Sesión perteneciente a usuario/lender válido | Reuso: `AUTH_REFRESH_REUSE_DETECTED` |
| `POST /auth/logout` | Refresh token | Público con token | Revoca solo la sesión indicada | `AUTH_LOGOUT` |
| `GET /auth/me` | Access token | Cualquier rol asignado | Contexto del usuario | No |
| `POST /auth/change-password` | Access token | Cualquier rol asignado excepto `LENDER_VIEWER` | Solo cuenta propia | `AUTH_PASSWORD_CHANGED` |
| `POST /lenders` | Access token | `PLATFORM_ADMIN` | Crea tenant y owner | `LENDER_CREATED` |
| `GET /lenders` | Access token | `PLATFORM_ADMIN` | Metadatos globales, sin datos financieros | No |
| `GET /lenders/{id}/owner` | Access token | `PLATFORM_ADMIN` | Datos de contacto del prestamista: CI, nacimiento, dirección y celular | No |
| `PATCH /lenders/{id}/status` | Access token | `PLATFORM_ADMIN` | Tenant por UUID global | `LENDER_STATUS_CHANGED` |
| `GET /platform/summary` | Access token | `PLATFORM_ADMIN` | Cuatro agregados administrativos, sin prestatarios ni finanzas | No |
| `GET /platform/organizations` | Access token | `PLATFORM_ADMIN` | Metadatos administrativos paginados | No |
| `GET /platform/audit` | Access token | `PLATFORM_ADMIN` | Solo eventos administrativos permitidos, sin imágenes de cambios | No |
| `POST /users` | Access token | `LENDER_OWNER` | Tenant del owner; solo rol `COLLECTOR` | `USER_CREATED` |
| `GET /users` | Access token | `PLATFORM_ADMIN`, `LENDER_OWNER` | Owner solo su tenant; admin solo cuentas de prestamistas y sin mostrar roles adicionales | No |
| `PATCH /users/{id}/status` | Access token | `PLATFORM_ADMIN`, `LENDER_OWNER` | Owner solo su tenant y no otros owners; admin solo cuentas con rol exclusivo de prestamista | `USER_STATUS_CHANGED` |
| `POST /users/{id}/reset-password` | Access token | `PLATFORM_ADMIN`, `LENDER_OWNER` | Mismas reglas que status | `AUTH_PASSWORD_RESET` |
| `GET /collections/queue` | Access token | `LENDER_OWNER`, `COLLECTOR` | Owner ve su tenant; cobrador solo cuotas de préstamos asignados activamente | No |
| `GET /borrowers` | Access token | `LENDER_OWNER`, `LENDER_VIEWER`, `COLLECTOR` | Owner/viewer leen su tenant; cobrador solo prestatarios con asignación activa | No |
| `GET /borrowers/{id}` | Access token | `LENDER_OWNER`, `LENDER_VIEWER`, `COLLECTOR`, `BORROWER` | Viewer tenant propio; cobrador por asignación; prestatario por vínculo portal | No |
| `GET /loans`, `GET /loans/{id}`, `GET /loans/{id}/schedule` | Access token | `LENDER_OWNER`, `LENDER_VIEWER`, `COLLECTOR`, `BORROWER` | Viewer solo consulta préstamos de su tenant; cobrador/prestatario sujetos a asignación/vínculo | No |
| `GET /loans/{id}/assignments` | Access token | `LENDER_OWNER`, `COLLECTOR` | Owner ve historial del tenant; cobrador ve sus vínculos en préstamos asignados | No |
| `POST /loans/{id}/assignments` | Access token | `LENDER_OWNER` | Cobrador activo del mismo tenant; permite varios cobradores por préstamo | `COLLECTOR_ASSIGNED_TO_LOAN` |
| `DELETE /loans/{id}/assignments/{assignment_id}` | Access token | `LENDER_OWNER` | Solo asignación del préstamo y tenant propios; conserva fila histórica | `COLLECTOR_UNASSIGNED_FROM_LOAN` |
| `POST /loans/{id}/assignments/{assignment_id}/reassign` | Access token | `LENDER_OWNER` | Reemplaza una asignación en la misma transacción; conserva las demás | `COLLECTOR_REASSIGNED` |
| `GET /collectors`, `GET /collectors/{id}/loans`, `GET /collectors/{id}/payments` | Access token | `LENDER_OWNER` | Solo cobradores del tenant | No |
| `GET /collectors/me/dashboard`, `GET /collectors/me/payments` | Access token | `COLLECTOR` | Solo pagos registrados por el usuario | No |
| `GET /collectors/me/borrowers-attended` | Access token | `COLLECTOR` | Solo prestatarios atendidos por pagos propios vigentes en el período | No |
| `GET /reports/*`, `POST /reports/*` | Access token | `LENDER_OWNER` | Informes generales solo del tenant del prestamista | Según captura/exportación |
| `GET /reports/operations-dashboard` | Access token | `LENDER_OWNER`, `LENDER_VIEWER` | Solo indicadores de su tenant; sin operaciones de escritura | No |
| `GET /cash-settlements`, `GET /cash-settlements/{id}` | Access token | `LENDER_OWNER`, `COLLECTOR` | Tenant propio; el cobrador solo sus rendiciones | No |
| `GET /cash-settlements/preview`, `POST /cash-settlements`, entregas y nueva presentación | Access token | `COLLECTOR` | Solo pagos y arqueos propios | Eventos de rendición |
| `GET /cash-settlements/collectors/{id}/preview`, revisión de pagos, observación y confirmación | Access token | `LENDER_OWNER` | Solo tenant propio; no confirma su propia rendición | Eventos de revisión |

## 3. Reglas por rol

### `PLATFORM_ADMIN`

- Gestiona tenants y cuentas exclusivas de prestamistas; no gestiona cuentas
  con roles adicionales ni cuentas de cobradores o prestatarios.
- Lista las cuentas de prestamistas, incluidas las de roles mixtos, sin revelar
  sus roles adicionales; el resumen solo agrega organizaciones y prestamistas.
- Consulta únicamente auditoría administrativa autorizada, sin estados
  anteriores o posteriores.
- Puede crear un tenant con su owner.
- No crea cobradores directamente.
- No administra a otros administradores de plataforma.
- No tiene endpoints de cartera, préstamos, pagos o reportes privados.
- La presencia del rol de plataforma no habilita permisos operativos mediante
  roles adicionales; una asignación de ese rol dentro de un tenant tampoco
  habilita acceso de plataforma.
- No existe acceso de soporte excepcional en el MVP.

### `LENDER_OWNER`

- Opera únicamente dentro de `user_accounts.lender_id`.
- Crea y administra cobradores de su tenant.
- No crea owners ni admins.
- No administra a otro owner.
- No cambia su propio estado por API administrativa.
- No ve usuarios de otros tenants.

### `LENDER_VIEWER`

- Cuenta reservada para la demo con datos sintéticos; no debe asignarse en
  organizaciones con datos reales.
- Lee el resumen, los préstamos y los prestatarios de su propio tenant.
- La API rechaza sus métodos HTTP de escritura; `app.read_only=true` activa
  políticas RLS restrictivas que bloquean INSERT/UPDATE/DELETE en PostgreSQL.
- No puede cambiar su contraseña ni administrar cuentas. La cuenta debe
  provisionarse con `must_change_password=false` mediante el proceso controlado
  del entorno sintético; ese proceso aún está pendiente.

### `COLLECTOR`

- Puede autenticarse y consultar su identidad.
- No gestiona cuentas ni tenants.
- Para préstamos: helper `ensure_collector_loan_access` exige asignación activa.
- Para prestatarios: implementado en Fase 5; solo ve prestatarios vinculados a préstamos con asignación activa.
- Para cola y préstamos: exige asignación activa. El historial personal de pagos muestra
  únicamente cobros registrados por el usuario, aun tras retirar la asignación.
- No accede a reportes generales ni arqueos ajenos. El saldo a favor sigue siendo
  global por prestatario y su aplicación conserva las reglas del motor existente.

### `BORROWER`

- Puede autenticarse y consultar su identidad.
- No gestiona cuentas ni tenants.
- Helper `ensure_borrower_self_access` exige `BorrowerPortalAccount` y mismo lender.
- El vínculo portal se implementó en Fase 5 (`BorrowerPortalAccount`).

## 4. Helpers de autorización reutilizables

| Helper | Uso previsto | Resultado denegado |
|---|---|---|
| `require_roles(...)` | Dependencia de rol en endpoints | `403` |
| `require_tenant_lender(...)` | Endpoints que requieren tenant | `403` |
| `ensure_lender_scope(...)` | Recurso por UUID | `404` |
| `ensure_collector_loan_access(...)` | Préstamos/cuotas/pagos de cobrador | `403` sin rol, `404` sin asignación/tenant |
| `ensure_borrower_self_access(...)` | Recursos propios del portal | `403` sin rol, `404` sin vínculo/tenant |

## 5. Cobertura de pruebas

| Archivo | Cobertura |
|---|---|
| `tests/test_auth.py` | Login, tokens, refresh, logout, cambio de contraseña, auditoría, seed idempotente |
| `tests/test_config.py` | Secreto JWT mínimo y fail-fast en producción |
| `tests/test_rbac.py` | Roles, escalamiento, cuentas, tenants, UUID tampering, suspensión |
| `tests/test_authorization.py` | Asignación activa de cobrador y propiedad de borrower |
| `tests/test_collections.py` | Asignación múltiple, cola por fecha efectiva, acceso a pagos y revocación al desasignar |
| `tests/test_db_metadata.py` | Sesiones, slug, token_version, unicidad e invariantes |
| `tests/test_health.py` | Health público |

## 6. Pruebas obligatorias P-06-S1

| Requisito | Estado |
|---|---|
| Impedir acceso de cobrador a préstamos/clientes no asignados | Probado en helper, préstamos, cola y registro de pagos de Fase 8 |
| Impedir acceso de prestatario a préstamos ajenos | Helper de ownership y prueba de borrower ajeno; endpoints concretos en Fase 5/6 |
| Impedir acceso cruzado entre organizaciones | Probado en gestión de usuarios y helpers |
| Cambiar UUID en URL no permite acceder a recursos ajenos | Probado con IDs de usuarios de otro tenant (`404`) |
| Permisos en backend independientes de UI | Probado con `TestClient` |
| Respuestas de autorización y registros de seguridad | Probado en auth y auditoría |

## 7. Extensiones futuras

Cada endpoint de dominio deberá añadir una fila con:

- rol requerido;
- query/filtro por `lender_id`;
- chequeo de ownership/asignación;
- pruebas de UUID tampering;
- evento de auditoría cuando corresponda.

RLS sigue pendiente como defensa adicional; debe negar al contexto de plataforma
los datos privados de prestatarios y finanzas, y no sustituye estas comprobaciones.
Ver el diseño y sus prerrequisitos en [Fase 11](../phase-11/README.md).
