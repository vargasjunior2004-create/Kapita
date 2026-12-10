# Matriz RBAC — Fase 1

## 1. Principios (P-06 / P-06-S1)

- Autorización aplicada en backend; frontend no es barrera de seguridad.
- Validar: rol del usuario, organización, permiso sobre operación, relación con recurso solicitado, asignación cuando corresponda.
- Contexto de organización obtenido de sesión autenticada.
- Operaciones financieras críticas generan auditoría.
- Admin plataforma no tiene acceso automático a operaciones financieras privadas de prestamistas.

## 2. Roles

| Rol | Alcance |
|---|---|
| `PLATFORM_ADMIN` | Plataforma/cuentas. Sin acceso automático a carteras/pagos/datos financieros privados. |
| `LENDER_OWNER` | Tenant completo: cartera, prestatarios, préstamos, cobradores, pagos, condonaciones, reportes. |
| `COLLECTOR` | Solo asignaciones dentro de su lender. |
| `BORROWER` | Solo recursos propios. |

## 3. Matriz base aprobada (P-06)

| Funcionalidad | Admin plataforma | Prestamista | Cobrador | Prestatario |
|---|---:|---:|---:|---:|
| Gestionar cuentas de plataforma | Sí | No | No | No |
| Gestionar prestatarios | No* | Sí | Consulta asignados | Consulta propio |
| Crear préstamos | No | Sí | No | No |
| Modificar condiciones | No | Sí | No | No |
| Asignar cobradores | No | Sí | No | No |
| Registrar pagos | No | Sí | Sí, asignados | No |
| Solicitar reversión | No | Sí | Sí | No |
| Aprobar reversión | No | Sí | No | No |
| Autorizar condonación | No | Sí | No | No |
| Ver reportes financieros | No* | Sí | Limitados | Propios |
| Consultar cronograma | No | Sí | Asignados | Propio |

\* Admin plataforma puede soporte/gestión de cuentas, sin acceso automático a carteras/pagos/datos financieros privados.

## 4. Matriz extendida (P-06-S1)

| Recurso / acción | Prestamista | Cobrador | Prestatario | Condición |
|---|---:|---:|---:|---|
| Consultar prestatarios | Cartera propia | Asignados | No | Verificar lender y asignación |
| Crear prestatarios | Sí | No | No | lender del usuario |
| Consultar préstamos | Cartera propia | Asignados | Propios | Ownership/asignación |
| Crear préstamos | Sí | No | No | lender del usuario |
| Consultar cuotas | Sí | Asignadas | Propias | Ownership/asignación |
| Registrar pagos | Sí | Asignados | No | Asignación activa |
| Solicitar reversión | Sí | Asignados | No | Motivo obligatorio |
| Aprobar/ejecutar reversión | Sí | No | No | Autorización prestamista |
| Crear/ejecutar condonaciones | Sí | No | No | Prestamista autoriza |
| Solicitar condonación | Sí | Sí | No | Cobrador no aprueba |
| Confirmar excedentes | Sí | Con instrucción expresa | No | Registrar quién/cuándo/opción |
| Consultar reportes | Sí | Limitados | No | Alcance por rol |
| Consultar saldo a favor | Sí | Asignados/limitado por definir | Propio | Mismo borrower/lender |

## 5. Reglas de enforcement

- Toda petición autenticada resuelve identidad, rol y `lender_id`.
- Repositorios/queries filtran por `lender_id`.
- Recursos por ID verifican pertenencia al tenant antes de retornar/modificar.
- Cobrador valida `CollectorAssignment` activa por préstamo.
- Prestatario valida vínculo `BorrowerPortalAccount`.
- Cambiar UUID en URL no debe permitir acceso a recursos ajenos.
- Admin plataforma: sin acceso operativo por defecto a datos financieros privados; soporte excepcional solo con política explícita, temporal, auditada.

## 6. Pruebas obligatorias (P-06-S1)

- Impedir acceso de un cobrador a clientes de otro cobrador.
- Impedir acceso de un prestatario a préstamos ajenos.
- Impedir acceso cruzado entre organizaciones.
- Verificar que cambiar UUID en una URL no permita consultar recursos ajenos.
- Verificar permisos en backend independientemente de la interfaz.
- Comprobar respuestas de autorización y registros de seguridad.

## 7. Trabajo técnico derivado

- Elaborar matriz técnica completa vinculando cada endpoint definitivo con permisos y reglas de acceso.
- Definir pruebas automatizadas por endpoint/recurso antes de implementar Fase 4+.