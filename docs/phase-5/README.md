# Fase 5 — Prestatarios y portal base

## Estado

- **Fase:** 5 — Prestatarios y portal base
- **Estado:** completada y validada por el propietario
- **Gate:** acceso por rol validado → **cumplido y aprobado**
- **Migración:** `backend/alembic/versions/2cb564c21d57_borrower_document_uniqueness.py`

## Objetivo

Implementar la gestión de prestatarios dentro de cada prestamista y el provisionamiento de su cuenta de portal, sin incorporar todavía préstamos, cuotas, pagos ni reportes financieros.

## Alcance implementado

### Gestión de prestatarios

- Creación de prestatarios por el propietario del tenant.
- Listado y consulta con alcance por rol.
- Actualización de datos de contacto y estado.
- Desactivación lógica mediante `status`; no existe borrado físico.
- Documento de identidad único por prestamista, sin distinguir mayúsculas/minúsculas.
- Auditoría de creación, actualización y cambio de estado.

### Cuenta portal del prestatario

- Provisionamiento por el propietario de una cuenta de login vinculada al prestatario.
- La cuenta usa el modelo existente `UserAccount` con rol `BORROWER` y el vínculo `BorrowerPortalAccount`.
- El prestatario inicia sesión con `lender_slug`, igual que los usuarios del tenant.
- Un prestatario solo puede consultar su propio registro.
- El propietario puede administrar el ciclo de vida de la cuenta portal con los endpoints de `/users` ya existentes (estado y reset de contraseña).

### Aislamiento y RBAC

- El `lender_id` se obtiene de la sesión, nunca del cuerpo de la petición.
- Recursos de otro tenant devuelven `404` para no revelar su existencia.
- El administrador de plataforma no tiene acceso operativo a prestatarios.
- Los cobradores solo ven prestatarios vinculados a préstamos con asignación activa.
- Los prestatarios no pueden listar prestatarios ni gestionar cuentas.

## Endpoints implementados

| Método | Endpoint | Acceso | Regla principal |
|---|---|---|---|
| `GET` | `/api/v1/borrowers/me` | `BORROWER` | Devuelve el prestatario vinculado a la cuenta portal |
| `GET` | `/api/v1/borrowers` | `LENDER_OWNER`, `COLLECTOR` | Owner ve su tenant; cobrador solo asignados |
| `POST` | `/api/v1/borrowers` | `LENDER_OWNER` | Crea dentro del tenant del propietario |
| `GET` | `/api/v1/borrowers/{id}` | Owner, cobrador asignado, prestatario propio | Aislamiento por tenant y ownership/asignación |
| `PATCH` | `/api/v1/borrowers/{id}` | `LENDER_OWNER` | Actualiza perfil o estado; audita cambios |
| `POST` | `/api/v1/borrowers/{id}/portal-account` | `LENDER_OWNER` | Crea login `BORROWER` y vínculo portal |

La cuenta portal se desactiva con `PATCH /api/v1/users/{user_account_id}/status` y su contraseña se resetea con `POST /api/v1/users/{user_account_id}/reset-password`.

## Decisiones técnicas

- **D5-01 — Q-02 resuelta:** el cobrador ve únicamente prestatarios vinculados a préstamos con asignación activa a su usuario. No ve el historial completo del prestatario ni prestatarios sin asignación.
- **D5-02 — Sin borrado físico:** los prestatarios se desactivan con `status = INACTIVE`; futuros préstamos y pagos conservan sus referencias históricas.
- **D5-03 — Documento único:** el documento se normaliza a mayúsculas y es único por `lender_id`. La migración normaliza datos existentes antes de crear el índice único.
- **D5-04 — Portal sobre cuentas existentes:** no se crea una tabla de credenciales separada; se reutiliza `user_accounts`, `user_roles` y `borrower_portal_accounts`.
- **D5-05 — Un portal por prestatario:** solo el propietario provisiona; se exige prestatario activo, correo único en el tenant y una sola cuenta portal por prestatario.
- **D5-06 — Desactivación del prestatario:** al pasar a `INACTIVE` se desactiva la cuenta portal, se incrementa `token_version` y se revocan sus sesiones. Reactivar al prestatario no restaura el acceso automáticamente; el propietario debe reactivar la cuenta en `/users`.
- **D5-07 — Acceso propio:** el prestatario puede usar `/borrowers/me` o el UUID de su propio registro; no puede listar ni modificar prestatarios.
- **D5-08 — Admin plataforma:** sin acceso a datos de prestatarios en el MVP.
- **D5-09 — Datos expuestos al cobrador:** solo el perfil de contacto necesario para cobranza. La información de la cuenta portal se reserva al propietario.
- **D5-10 — Sin lógica financiera:** esta fase no crea préstamos, cuotas, pagos, saldos ni reportes.

## Modelo de datos

### Cambio de esquema

- `borrowers`: el índice `ix_borrowers_lender_document` pasa a ser único sobre `(lender_id, document_number)`.
- La migración normaliza documentos existentes (`trim`, mayúsculas, vacío → `NULL`) antes de crear el índice.
- Si existieran duplicados previos por documento dentro de un mismo tenant, la migración falla y requiere depuración manual antes de reintentar.

### Tablas reutilizadas

- `borrowers`: datos del prestatario y estado.
- `borrower_portal_accounts`: vínculo uno-a-uno entre prestatario y cuenta de login.
- `user_accounts` + `user_roles`: credenciales y rol `BORROWER` con alcance de tenant.

## Validación ejecutada

- `pytest` → **48 pruebas aprobadas** (11 nuevas de Fase 5).
- `ruff check .` → OK.
- `mypy app` → OK.
- `alembic downgrade -1` + `alembic upgrade head` → OK.
- Migración head: `2cb564c21d57`.
- `docker compose build backend` → OK.
- Backend en contenedor respondió `GET /api/v1/health` con `{"status":"ok"}`.
- OpenAPI expone 6 operaciones de prestatarios y portal.

## Pruebas de seguridad cubiertas

- Owner crea y lista solo prestatarios de su tenant.
- Admin de plataforma no puede listar, consultar, crear, editar ni provisionar.
- Acceso cruzado entre tenants devuelve `404` para consulta, edición y portal.
- Documento duplicado en el mismo tenant devuelve `409`; el mismo documento en otro tenant se permite.
- Cobrador sin asignación no ve prestatarios; con asignación activa ve solo el prestatario vinculado.
- Cobrador no puede crear, editar ni provisionar cuentas portal.
- Prestatario solo accede a su propio registro; no puede listar ni modificar.
- Cuenta portal duplicada, correo duplicado y prestatario inactivo devuelven `409`.
- Desactivar un prestatario invalida tokens y bloquea el login del portal.
- Reactivar el prestatario no restaura el portal sin reactivar la cuenta.
- Cuenta `BORROWER` sin vínculo portal recibe `404` en `/borrowers/me`.
- Actualizaciones vacías o con nombre/estado nulo se rechazan con `422`.

## Fuera de alcance / pendiente

- Interfaz React para gestión de prestatarios y portal.
- Endpoints de préstamos, cuotas, pagos y reportes.
- Auto-registro del prestatario, recuperación por correo y MFA.
- Borrado físico de prestatarios.
- Endpoints de asignación de cobradores (Fase 8).
- RLS como defensa adicional.
- Revisión legal del tratamiento de datos personales en Bolivia.

## Criterio de salida

El gate se cumple con la gestión de prestatarios, el provisionamiento del portal y las pruebas de acceso por rol aprobadas. **Fase 5 completada y aprobada por el propietario.** La Fase 6 — Motor financiero y préstamos fue autorizada y completada posteriormente.
