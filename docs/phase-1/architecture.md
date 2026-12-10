# Arquitectura — Fase 1

## 1. Resumen

Arquitectura modular, con backend como fuente de verdad financiera, aislamiento por prestamista y auditoría append-only. MVP web para Bolivia, moneda BOB.

## 2. Arquitectura lógica

```mermaid
flowchart LR
    subgraph Clients[Clientes Web - React TS Tailwind]
        A[Admin Plataforma UI]
        P[Prestamista UI]
        C[Cobrador UI]
        B[Portal Prestatario]
    end

    subgraph Backend[FastAPI - Python]
        API[API REST / OpenAPI]
        AUTH[AuthN propia + RBAC + propiedad recurso]
        TENANT[Contexto Tenant Lender]
        BORR[Prestatarios]
        LOAN[Préstamos y Cronogramas versionados]
        PAY[Pagos/Allocations/Excedentes/Saldo a favor]
        REV[Reversiones]
        COND[Condonaciones]
        COL[Asignaciones Cobrador]
        CAL[Calendario/feriados]
        REP[Dashboard/Reportes]
        AUD[Auditoría]
        FIN[Motor Financiero FLAT_TOTAL_TERM]
    end

    subgraph Data[PostgreSQL en Supabase]
        PG[(PostgreSQL NUMERIC/UUID)]
        ALEMBIC[Alembic]
    end

    A --> API
    P --> API
    C --> API
    B --> API

    API --> AUTH
    AUTH --> TENANT
    API --> BORR
    API --> LOAN
    API --> PAY
    API --> REV
    API --> COND
    API --> COL
    API --> CAL
    API --> REP
    API --> AUD

    LOAN --> FIN
    PAY --> FIN
    REV --> FIN
    COND --> FIN
    REP --> FIN

    AUTH --> PG
    BORR --> PG
    LOAN --> PG
    PAY --> PG
    REV --> PG
    COND --> PG
    COL --> PG
    CAL --> PG
    REP --> PG
    AUD --> PG
    ALEMBIC --> PG
```

## 3. Responsabilidades por capa

| Capa | Responsabilidad | Restricciones |
|---|---|---|
| Frontend (React + TS + Tailwind) | UI por rol, formularios, validación de forma, visualización, confirmaciones de flujo. | No calcula saldos/intereses oficiales; no es barrera de seguridad; no conecta directo a PostgreSQL. |
| Backend (FastAPI) | AuthN propia, RBAC, comprobación de propiedad, validación, motor financiero, transacciones, auditoría, API. | Toda regla financiera y autorización se aplica aquí. |
| DB (PostgreSQL/Supabase) | Persistencia, integridad, constraints, índices, NUMERIC, migraciones. | Supabase como PostgreSQL gestionado; sin Supabase Auth/Storage/Data API directa desde frontend. |
| Infra (Docker/Render) | Reproducibilidad local, despliegue, variables de entorno, secretos. | No hardcodear credenciales; documentar límites free tier. |

## 4. Módulos de dominio (backend)

| Módulo | Responsabilidad |
|---|---|
| `auth` | Login, hash de contraseñas, sesiones/tokens, identidad actual. |
| `rbac` | Roles, capacidades, comprobación organización/propiedad/asignación. |
| `tenants/lenders` | Tenant/prestamista, configuración. |
| `borrowers` | Prestatarios, cuenta portal, estado. |
| `loans` | Préstamos, snapshot original, cronogramas versionados, estados. |
| `financial_engine` | Cálculos puros FLAT_TOTAL_TERM, redondeo determinista, distribución proporcional. |
| `payments` | Pagos, allocations, confirmación excedentes, saldo a favor. |
| `reversals` | Solicitud/aprobación/aplicación, movimientos inversos por allocation. |
| `condonations` | Condonaciones parciales/totales, autorización, estados. |
| `collections` | Asignación cobrador-préstamo, cola día/vencidas. |
| `calendar` | Días habilitados, feriados nacionales/locales, excepciones por prestamista. |
| `reports` | Cartera, vencidas, cobros día, recaudado vs condonado. |
| `audit` | Eventos append-only. |

## 5. Aislamiento multi-prestamista

- **Tenant = Prestamista (`lender_id`)**.
- Todas las tablas de negocio incluyen `lender_id` o relación inquebrantable.
- `lender_id` obtenido del contexto autenticado, no de input confiable del cliente.
- Validación por recurso: rol, organización, permiso, relación con recurso, asignación cuando corresponda (P-06-S1).
- Admin plataforma: limitado a metadatos de organizaciones, cuentas de
  prestamistas y auditoría administrativa; sin consultas de prestatarios ni
  datos financieros, incluidos sus agregados.

## 6. Seguridad (P-07-S1)

- **AuthN:** propia en FastAPI.
- **Hash:** Argon2id o algoritmo equivalente seguro.
- **Credenciales:** variables de entorno o gestor de secretos; rotación; no secretos en Git; separar dev/prod.
- **Acceso a datos:** React no se conecta directamente a PostgreSQL; FastAPI controla operaciones; credenciales privilegiadas en servidor.
- **RLS:** pendiente de diseño, implementación y pruebas. Debe negar al
  contexto de plataforma acceso a prestatarios y datos financieros, y comprobar
  organización, propiedad y asignación para los roles operativos. Usar roles
  de base sin `BYPASSRLS` ni privilegios que omitan políticas y contexto
  autenticado limitado a la transacción, seguro frente al pool de conexiones.
  RLS no sustituye la autorización FastAPI; probar con roles reales sin
  bypass y entre organizaciones. No se han inspeccionado políticas externas.
- **Respaldos:** backups automáticos según plan contratado; definir objetivos de recuperación; pruebas periódicas de restauración; procedimiento documentado.
- **Supabase Auth/Storage/Data API:** fuera del MVP.

## 7. Integridad financiera

- `Decimal` en Python, `NUMERIC(14,2)` en PostgreSQL.
- Transacciones atómicas para: formalización préstamo, registro pago+allocations+resolución excedente, reversión, condonación, consumo saldo a favor.
- Pagos inmutables; correcciones por reversión.
- Reversiones generan movimientos inversos vinculados a allocations originales; no redistribuyen pagos posteriores (P-04-S1).
- Condonación es movimiento independiente, no pago (P-03).
- Saldo a favor derivado de movimientos registrados (P-02-S2).

## 8. Versionado de cronograma (P-08-S1)

- Cambio de frecuencia post-formalización crea nueva versión de cronograma.
- Se conserva cronograma anterior e histórico de vencimientos.
- Cuotas pagadas no se modifican.
- Cuotas futuras pendientes se recalculan conforme a nueva configuración aprobada.
- Sistema identifica cronograma vigente.
- Requiere autorización del prestamista, motivo y auditoría.

## 9. Observabilidad y auditoría

- Audit log append-only.
- Eventos: autenticación relevante, CRUD sensible, formalización préstamo, versionado cronograma, pagos, allocations, confirmaciones excedente, saldo a favor, reversiones, condonaciones, asignaciones, cambios calendario/config.
- Sin secretos/PII innecesaria en logs.