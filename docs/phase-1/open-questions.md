# Preguntas abiertas y especificaciones pendientes — Fase 1

## 1. Decisiones aprobadas

### P-01 a P-08 (política funcional) — APROBADAS

| ID | Decisión | Estado |
|---|---|---|
| P-01 | Distribución proporcional de abonos entre capital e interés | APROBADA |
| P-02 | Excedentes con confirmación; sin distribución automática inicial | APROBADA |
| P-03 | Condonación parcial/total con autorización del prestamista | APROBADA |
| P-04 | Reversión parcial/total con motivo y autorización | APROBADA |
| P-05 | Traslado al siguiente día habilitado conservando fecha original | APROBADA |
| P-06 | RBAC con separación de responsabilidades | APROBADA |
| P-07 | Supabase como PostgreSQL gestionado; auth propia en FastAPI | APROBADA |
| P-08 | Quincenal = 15 días calendario | APROBADA |

### P-01-S1 a P-08-S1 (subdecisiones) — APROBADAS

| ID | Decisión | Estado |
|---|---|---|
| P-01-S1 | Centavos residuales: redondeo determinista, segundo componente por diferencia, pruebas límite | APROBADA |
| P-02-S1 | Cobrador confirma excedente con instrucción expresa del prestatario; registro quién/cuándo/opción | APROBADA |
| P-02-S2 | Saldo a favor como entidad independiente + movimientos; no expira; no consumo sin confirmación; devolución efectivo fuera MVP | APROBADA |
| P-03-S1 | Estados cuota/préstamo tras condonación; combinación pago+condonación => LIQUIDADA_POR_CONDONACION | APROBADA |
| P-04-S1 | Reversión exacta de allocations originales; movimientos inversos; no redistribuir pagos posteriores; advertir dependencias | APROBADA |
| P-05-S1 | Calendario Bolivia referencia; feriados locales/excepciones manuales; sin API externa; no modifica formalizados | APROBADA |
| P-06-S1 | RBAC + propiedad/organización/asignación; matriz técnica por endpoint; pruebas obligatorias | APROBADA |
| P-07-S1 | FastAPI controla acceso; RLS defensa adicional; secretos/rotación; backups y restauración documentados | APROBADA |
| P-08-S1 | Mensual día ancla; personalizada 1-365; cambio frecuencia versiona cronograma y conserva histórico | APROBADA |

## 2. Trabajos técnicos derivados (antes de implementación, no nuevas decisiones de negocio)

| ID | Trabajo | Impacto |
|---|---|---|
| T-01 | Traducir reglas a invariantes del modelo de datos | Modelo físico, constraints |
| T-02 | Definir transacciones y restricciones de integridad | SQLAlchemy, PostgreSQL, concurrencia |
| T-03 | Completar matriz RBAC con todos los endpoints definitivos | Backend, tests seguridad |
| T-04 | Definir estados y eventos en el modelo de dominio | Máquina de estados, auditoría |
| T-05 | Especificar casos de prueba y resultados esperados | Tests unitarios/integración |
| T-06 | Diseñar versionado de cronogramas y operaciones auditables | Loans, installments, audit |
| T-07 | Definir procedimiento operativo de respaldos y restauración | Infra/operación |

## 3. Preguntas abiertas residuales (menor prioridad / resolver en fases posteriores)

| ID | Pregunta | Impacto | Fase sugerida |
|---|---|---|---|
| Q-03 | ¿Métricas exactas de “cartera, cuotas vencidas, cobros al día, etc.”? | Reportes | **Resuelta en Fase 10:** saldo activo por cobrar, cuotas vencidas y saldo, cuotas con vencimiento hoy y saldo, recaudación neta del período y condonaciones aplicadas separadas del efectivo. |
| Q-04 | ¿Saldo a favor reutilizable entre préstamos del mismo prestatario? | Modelo financiero | Fase 7 (recomiendo limitar inicialmente) |
| Q-06 | Zona horaria operativa para cortes diarios/reportes | Vencimientos/reportes | **Resuelta en Fase 10:** `America/La_Paz`; rangos de fechas interpretados desde medianoche local, timestamps convertidos a UTC para consultas. |
| Q-07 | ¿Recibos/comprobantes internos de pago en MVP? | UX/legal | Fase 7 |
| Q-08 | ¿Reversión requiere doble control siempre o configurable por monto? | Control interno | Fase 7 |

### Resueltas en Fase 4

- **Q-01:** el admin plataforma **no** tendrá acceso de soporte excepcional a datos privados en el MVP. Cualquier acceso futuro requerirá política explícita, temporal y auditada.
- **Q-05:** no habrá auto-registro ni recuperación por correo en el MVP. El admin plataforma se crea por seed; owners y cobradores reciben credenciales definidas por un administrador. Propietarios/admins pueden resetear contraseñas y cada usuario puede cambiar la suya.

### Resueltas en Fase 5

- **Q-02:** el cobrador ve únicamente prestatarios vinculados a préstamos con asignación activa a su usuario. No accede al historial completo del prestatario ni a prestatarios sin asignación. El detalle expone solo el perfil de contacto necesario para cobranza.

## 4. Dependencias externas

- Revisión legal Bolivia para tasas, contratos, divulgaciones y tratamiento de datos.
- Confirmación de límites operativos Render free tier.
- Confirmación de plan/backups Supabase.