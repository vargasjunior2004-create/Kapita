# Flujos — Fase 1

## 1. Formalización de préstamo (FLAT_TOTAL_TERM)

```mermaid
flowchart TD
    A[Prestamista crea préstamo] --> B[Ingresa capital, tasa total, plazo, frecuencia, fecha inicio]
    B --> C[Backend valida datos]
    C --> D[Motor FLAT_TOTAL_TERM: interés = capital * tasa_total]
    D --> E[Total = capital + interés]
    E --> F[Genera cuotas fijas; ajusta última cuota]
    F --> G[Genera fechas deterministas P-08/P-08-S1]
    G --> H[Aplica calendario P-05/P-05-S1: conserva fecha original, calcula ajustada]
    H --> I[Vista previa]
    I --> J{Formalizar?}
    J -- No --> K[No persiste cronograma contractual]
    J -- Sí --> L[Transacción DB]
    L --> M[Guardar Loan + LoanOriginalTerms + LoanScheduleVersion VIGENTE + Installments]
    M --> N[AuditEvent]
```

## 2. Cambio de frecuencia post-formalización (P-08-S1)

```mermaid
flowchart TD
    A[Prestamista solicita cambio de frecuencia] --> B[Backend valida autorización y estado préstamo]
    B --> C[Registra motivo y usuario]
    C --> D[Conserva cuotas pagadas e historial de vencimientos]
    D --> E[Genera nueva versión de cronograma para cuotas futuras pendientes]
    E --> F[Marca versión anterior como HISTORICO]
    F --> G[Marca nueva versión como VIGENTE]
    G --> H[Actualiza loan.current_schedule_version_id]
    H --> I[AuditEvent con antes/después y motivo]
```

## 3. Abono parcial y distribución proporcional (P-01/P-01-S1)

```mermaid
flowchart TD
    A[Usuario autorizado registra abono] --> B[Selecciona cuota e ingresa importe recibido]
    B --> C[Valida permisos, tenant, asignación cobrador]
    C --> D[Valida importe > 0 y elegibilidad]
    D --> E{Importe <= saldo cuota?}
    E -- Sí --> F[Calcula distribución proporcional sobre saldos pendientes]
    F --> G[Aplica redondeo determinista P-01-S1: primer componente redondeado, segundo por diferencia]
    G --> H[Transacción: Payment + PaymentAllocation]
    H --> I[Actualiza saldos/estado cuota]
    I --> J[Recalcula estado préstamo]
    J --> K[AuditEvent]
    E -- No --> L[Flujo excedente P-02/P-02-S1]
```

## 4. Excedente con confirmación (P-02/P-02-S1/P-02-S2)

```mermaid
flowchart TD
    A[Sistema detecta importe > saldo cuota] --> B[Calcula excedente]
    B --> C[Presenta opciones: aplicar a siguientes cuotas en orden cronológico / mantener saldo a favor]
    C --> D{Hay confirmación válida?}
    D -- No --> E[Mantener excedente como saldo a favor sin aplicación automática]
    D -- Sí --> F[Registrar quién confirmó, cuándo, opción e instrucción expresa si cobrador]
    F --> G{Opción}
    G -- Aplicar a cuotas siguientes --> H[Previsualizar allocations en orden cronológico]
    G -- Mantener saldo a favor --> E
    H --> I[Usuario confirma]
    I --> J[Transacción DB]
    E --> J
    J --> K[Crear Payment importe real]
    K --> L[Crear PaymentAllocations]
    L --> M[Crear PaymentExcessResolution]
    M --> N[Si saldo a favor: crear/actualizar BorrowerCreditBalance + BorrowerCreditTransaction]
    N --> O[Actualizar saldos/estados]
    O --> P[AuditEvent]
```

## 5. Condonación (P-03/P-03-S1)

```mermaid
flowchart TD
    A[Usuario inicia condonación] --> B[Indica cuota, capital/interés/ambos, monto, motivo]
    B --> C[Backend valida permisos]
    C --> D{Rol}
    D -- Cobrador --> E[Registra solicitud; no ejecuta]
    D -- Prestamista --> F[Autoriza y ejecuta]
    F --> G[Transacción DB]
    G --> H[Valida saldos disponibles por componente]
    H --> I[Crea Condonation movimiento independiente]
    I --> J[Actualiza saldos cuota]
    J --> K[Recalcula estado cuota: si llega a cero por condonación => LIQUIDADA_POR_CONDONACION; si combinación pago+condonación => LIQUIDADA_POR_CONDONACION]
    K --> L[Recalcula estado préstamo: ACTIVO/ATRASADO/CERRADO/CANCELADO]
    L --> M[AuditEvent]
```

## 6. Reversión de pago (P-04/P-04-S1)

```mermaid
flowchart TD
    A[Solicitante crea reversión] --> B[Selecciona pago, monto parcial/total, motivo]
    B --> C[Valida monto disponible vigente]
    C --> D[Identifica allocations originales afectadas]
    D --> E{Hay operaciones dependientes posteriores?}
    E -- Sí --> F[Advertir y exigir revisión antes de autorizar]
    E -- No --> G[Continuar]
    F --> G
    G --> H[Registrar solicitud: AuditEvent reversal_requested]
    H --> I{Autorizador aprueba?}
    I -- No --> J[AuditEvent reversal_rejected]
    I -- Sí --> K[Transacción DB]
    K --> L[Crear PaymentReversal APLICADA]
    L --> M[Crear ReversalAllocations inversas vinculadas a allocations originales]
    M --> N[Actualizar estados allocations/pago]
    N --> O[Restaurar saldos cuotas afectadas]
    O --> P[Recalcular estados cuotas y préstamo considerando pagos, reversiones y condonaciones vigentes]
    P --> Q[No redistribuir pagos posteriores]
    Q --> R[AuditEvent reversal_applied]
```

## 7. Portal prestatario

```mermaid
flowchart TD
    A[Prestamista crea/vincula cuenta portal] --> B[UserAccount rol BORROWER + BorrowerPortalAccount]
    B --> C[Prestatario inicia sesión]
    C --> D[FastAPI AuthN]
    D --> E[RBAC resuelve lender_id y borrower_id]
    E --> F[Consulta solo recursos propios]
    F --> G[Ve préstamos, cuotas, saldos, pagos, historial]
```