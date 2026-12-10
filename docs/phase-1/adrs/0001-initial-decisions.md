# ADR 0001 — Decisiones iniciales de arquitectura y negocio

- **Estado:** Aprobado (Fase 1)
- **Fecha:** 2026-11-29
- **Decisores:** Propietario del proyecto
- **Contexto:** MVP de préstamos y cobranzas para Bolivia, plataforma individual por prestamista.

## Decisiones principales

### ADR-001: Stack tecnológico
React + TypeScript + Tailwind; Python + FastAPI; PostgreSQL; SQLAlchemy 2; Alembic; Docker + Docker Compose; Render.

### ADR-002: Aislamiento por prestamista
Tenant = prestamista (`lender_id`). Toda data de negocio aislada por tenant.

### ADR-003: Motor financiero FLAT_TOTAL_TERM
Interés una sola vez sobre capital inicial; tasa = porcentaje total del préstamo; cuotas fijas con ajuste en última. Ejemplo canónico: Bs 1000, 15%, 150 interés, 1150 total, 24 cuotas: 23x47.92 + 47.84.

### ADR-004: Precisión monetaria
BOB con `NUMERIC(14,2)`, `Decimal` en backend, nunca `FLOAT`.

### ADR-005: Pagos inmutables y reversiones auditadas
Pagos no se eliminan. Correcciones por reversiones parciales/totales auditadas.

### ADR-006: Abonos proporcionales (P-01/P-01-S1)
Distribución proporcional sobre saldos pendientes. Redondeo determinista: primer componente redondeado, segundo por diferencia; no exceder saldos; pruebas límite obligatorias.

### ADR-007: Excedentes con confirmación (P-02/P-02-S1/P-02-S2)
Sin aplicación silenciosa. Cobrador puede confirmar con instrucción expresa del prestatario; prestamista también. Sin confirmación, saldo a favor. Saldo a favor: entidad independiente + movimientos; no expira; no consumo sin confirmación; mismo borrower/lender; devolución efectivo fuera MVP.

### ADR-008: Condonaciones controladas (P-03/P-03-S1)
Condonación parcial/total capital/interés/ambos. Prestamista autoriza/ejecuta; cobrador solicita. Estados cuota: `PENDIENTE`, `PARCIAL`, `PAGADA`, `VENCIDA`, `LIQUIDADA_POR_CONDONACION`. Pago+condonación => `LIQUIDADA_POR_CONDONACION`. Préstamo: `ACTIVO`, `ATRASADO`, `CERRADO`, `CANCELADO`.

### ADR-009: Reversiones exactas por allocation (P-04/P-04-S1)
Revertir exactamente allocations originales; movimientos inversos vinculados; no redistribuir pagos posteriores; advertir operaciones dependientes; recalcular estados considerando pagos/reversiones/condonaciones vigentes.

### ADR-010: Calendario y feriados (P-05/P-05-S1)
Día no habilitado traslada al siguiente día habilitado conservando fecha original/ajustada/motivo. Calendario Bolivia de referencia; feriados locales/excepciones manuales; sin API externa requerida; cambios no modifican préstamos formalizados.

### ADR-011: RBAC y propiedad de recurso (P-06/P-06-S1)
4 roles. Backend valida rol, organización, permiso, relación con recurso, asignación. Admin plataforma sin acceso automático a datos financieros privados. Pruebas obligatorias de acceso cruzado y UUID tampering.

### ADR-012: Supabase como PostgreSQL gestionado (P-07/P-07-S1)
Supabase solo PostgreSQL gestionado. Auth propia FastAPI. React no conecta directo a DB. Credenciales privilegiadas en servidor; secretos por env/gestor; rotación; separación dev/prod. RLS defensa adicional, no sustituto. Backups automáticos, objetivos de recuperación, pruebas de restauración, procedimiento documentado.

### ADR-013: Frecuencias y versionado de cronograma (P-08/P-08-S1)
Diaria 1 día; semanal 7 días desde inicio; quincenal 15 días desde inicio; mensual mismo día ancla con ajuste fin de mes; personalizada 1-365. Cambio post-formalización requiere autorización, versiona cronograma, conserva histórico, no modifica cuotas pagadas, recalcula futuras pendientes. Cronograma vigente identificado claramente.