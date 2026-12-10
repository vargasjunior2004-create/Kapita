# Requisitos — Fase 1

## 1. Contexto

AppCredito es un MVP web para digitalizar el control de préstamos, cuotas y cobranzas en Bolivia, reemplazando tarjetas físicas y registros manuales. La plataforma es **individual por prestamista**, con aislamiento de datos.

## 2. Objetivo del MVP

Digitalizar el control de préstamos, cuotas y cobranzas, con trazabilidad financiera, aislamiento por prestamista y acceso por rol.

## 3. Roles

| Rol | Descripción |
|---|---|
| Administrador de plataforma | Gestiona la plataforma y sus cuentas. No administra automáticamente el dinero ni las operaciones privadas de cada prestamista. |
| Prestamista | Controla su cartera, prestatarios, préstamos, cobradores, pagos, condonaciones autorizadas y reportes. |
| Cobrador | Accede únicamente a sus asignaciones y registra operaciones permitidas. |
| Prestatario | Consulta exclusivamente sus propios préstamos, cuotas y pagos mediante cuenta con usuario y contraseña. |

## 4. Requisitos funcionales MVP

### 4.1 Autenticación y permisos
- Autenticación propia en FastAPI (P-07).
- Gestión de sesiones.
- Autorización RBAC aplicada en backend, con comprobación de organización, propiedad del recurso y asignación (P-06-S1).
- El frontend no es barrera de seguridad.

### 4.2 Prestatarios
- Registro y gestión de prestatarios por prestamista.
- Datos mínimos: nombre, documento/opcional, teléfono, email/opcional, dirección/opcional, estado.
- El prestamista crea la cuenta del prestatario para acceso al portal.

### 4.3 Préstamos
- Creación y administración de préstamos.
- Configuración de capital, tasa total, modalidad `FLAT_TOTAL_TERM`, plazo, frecuencia, fecha de inicio/desembolso.
- Frecuencia personalizada por préstamo (P-08/P-08-S1).
- Generación automática y determinista de cronograma.
- Conservación de condiciones originales al formalizar.
- Cambio de frecuencia post-formalización: requiere autorización del prestamista, versiona cronograma, conserva histórico, no modifica cuotas pagadas (P-08-S1).

### 4.4 Cronograma y cuotas
- Cuotas fijas con ajuste de redondeo en la última.
- Desglose capital e interés.
- Estados de cuota: `PENDIENTE`, `PARCIAL`, `PAGADA`, `VENCIDA`, `LIQUIDADA_POR_CONDONACION` (P-03-S1).
- Fecha original de vencimiento y fecha ajustada por día no habilitado (P-05).

### 4.5 Cobranzas
- Asignación de cobradores por préstamo.
- Cobrador consulta asignaciones y registra pagos permitidos.

### 4.6 Pagos y abonos
- Registro de pagos completos y abonos parciales.
- Abono reduce saldo pendiente de cuota seleccionada.
- Distribución proporcional capital/interés con redondeo determinista (P-01/P-01-S1).
- Excedentes: confirmación explícita; aplicar a cuotas siguientes en orden cronológico o mantener saldo a favor (P-02/P-02-S1). Sin distribución automática inicial.
- Saldo a favor como entidad independiente con movimientos; no expira automáticamente; no consumo sin confirmación (P-02-S2).
- Pagos no se eliminan; correcciones por reversión auditada.

### 4.7 Condonaciones
- Condonación parcial/total de capital, interés o ambos (P-03).
- Prestamista autoriza y ejecuta; cobrador puede solicitar, no aprobar.
- Movimiento independiente, no pago. Preserva importe contractual original.
- Estados y transiciones según P-03-S1.

### 4.8 Reversiones
- Reversión parcial/total con motivo, solicitante, autorizador, referencia (P-04).
- Revierte exactamente allocations originales; genera movimientos inversos; no redistribuye pagos posteriores (P-04-S1).
- No eliminación física del pago original.

### 4.9 Portal del prestatario
- Acceso autenticado.
- Consulta de préstamos, cuotas, saldos e historial propios.

### 4.10 Dashboard y reportes básicos
- Cartera.
- Cuotas vencidas.
- Cobros al día.
- Diferenciar dinero recaudado de deuda condonada (P-03-S1).
- Métricas básicas adicionales definibles con autorización.

### 4.11 Auditoría
- Historial y auditoría de operaciones críticas.
- Registro inmutable de eventos financieros y administrativos sensibles.
- Auditoría de confirmaciones de excedente, condonaciones, reversiones, cambios de cronograma.

## 5. Requisitos no funcionales

| Categoría | Requisito |
|---|---|
| Seguridad | RBAC backend, aislamiento por `lender_id`, hash Argon2id/equivalente, validación de entrada, menor privilegio. |
| Integridad financiera | Cálculos en backend, `NUMERIC(14,2)`, transacciones atómicas, no `FLOAT`. |
| Trazabilidad | Auditoría append-only, pagos inmutables, reversiones/condonaciones/saldos a favor trazables. |
| Disponibilidad/operación | Diseñado para Render free tier inicialmente; backups y restauración documentados (P-07-S1). |
| Mantenibilidad | Arquitectura modular, tipado, pruebas automatizadas, documentación. |
| Usabilidad | UI por rol, responsive web, claridad en saldos/estados. |
| Cumplimiento | Reglas sujetas a revisión legal aplicable en Bolivia. |

## 6. Fuera de alcance MVP

- Pasarelas de pago electrónicas, QR, banca móvil, conciliación bancaria.
- App móvil nativa / offline-first.
- Notificaciones automáticas WhatsApp/SMS/email.
- Mora automática, penalidades, seguros, comisiones complejas (salvo aprobación futura).
- Multi-moneda, multi-país.
- Marketplace / compartir prestatarios entre prestamistas.
- Contabilidad completa / facturación fiscal.
- Eliminación física de pagos.
- Distribución automática de excedentes.
- Devolución de saldo a favor en efectivo.
- Supabase Auth, Supabase Storage, Data API directa desde frontend.
- Edición libre de préstamos formalizados.

## 7. Supuestos y restricciones

- Moneda exclusiva BOB.
- Mercado inicial Bolivia.
- Supabase solo PostgreSQL gestionado; autenticación propia en FastAPI (P-07/P-07-S1).
- El prestamista crea la cuenta del prestatario.
- Asignación de cobrador por préstamo.
- Existe revisión legal.

## 8. Referencia AtomCredit (solo conceptual)

Se analizó AtomCredit en solo lectura. No se copió código. Hallazgos clave: sin tenant, RBAC débil, hashing inseguro, pagos sin reversión/allocations robustas, auditoría no funcional, motor financiero incompatible con FLAT_TOTAL_TERM. Se adopta solo referencia conceptual.

## 9. Criterios de aceptación de Fase 1

- Requisitos, reglas, arquitectura, modelo, flujos, RBAC, riesgos y roadmap documentados.
- Decisiones P-01-P-08 y subdecisiones P-01-S1-P-08-S1 registradas.
- Trabajos técnicos derivados identificados.
- No se creó código de aplicación.