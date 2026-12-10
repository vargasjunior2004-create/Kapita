# Reglas de negocio — Fase 1

## 1. Principios

- El backend es la fuente de verdad financiera.
- Toda operación financiera crítica es transaccional y auditable.
- Los pagos no se eliminan; se corrigen mediante reversiones auditadas.
- Las condiciones contractuales formalizadas se conservan.
- La moneda es BOB con `NUMERIC(14,2)`, nunca `FLOAT`.

## 2. Motor financiero `FLAT_TOTAL_TERM` (APROBADO)

### 2.1 Definición

- El interés se calcula una sola vez sobre el capital inicial.
- La tasa representa el **porcentaje total de interés del préstamo**, no una tasa mensual ni diaria.
- Fórmula:
  - `interés = capital × tasa_total / 100`
  - `total_a_devolver = capital + interés`
  - `cuota = total_a_devolver / número_de_cuotas` (con ajuste en última cuota)

### 2.2 Ejemplo canónico aprobado

| Concepto | Valor |
|---|---:|
| Capital | Bs 1.000,00 |
| Tasa total | 15% |
| Interés | Bs 150,00 |
| Total | Bs 1.150,00 |
| Plazo | 24 cuotas diarias |
| Cuotas 1-23 | Bs 47,92 |
| Cuota 24 | Bs 47,84 |
| Suma | Bs 1.150,00 |

**No interpretar el 15% como interés mensual o diario.**

### 2.3 Redondeo

- BOB con precisión `NUMERIC(14,2)`.
- Redondear importes a dos decimales.
- Ajustar la última cuota para que la suma de todas coincida exactamente con el total contractual.
- Cálculos internos con `Decimal`; persistencia en `NUMERIC`.

### 2.4 Inmutabilidad post-formalización

- Una vez formalizado, las condiciones se conservan.
- Se guarda snapshot de condiciones originales (`LoanOriginalTerms`).
- Cualquier modificación posterior requiere procedimiento explícito, autorización y registro histórico.
- Cambios de frecuencia post-formalización: ver P-08-S1.

## 3. Frecuencias de cobro (P-08 / P-08-S1 APROBADAS)

| Frecuencia | Regla |
|---|---|
| Diaria | Cada 1 día calendario |
| Semanal | Cada 7 días desde la fecha inicial |
| Quincenal | Cada 15 días desde la fecha inicial |
| Mensual | Mismo día ancla de cada mes, con ajuste al último día disponible |
| Personalizada | Cada N días calendario; N permitido: 1 a 365 |

### 3.1 Regla mensual (día ancla)

- Se conserva el día ancla original.
- Ejemplo con día ancla 31: 31 ene, 28/29 feb, 31 mar, 30 abr.
- No se utiliza la última fecha ajustada como nuevo día ancla.

### 3.2 Regla personalizada

- Intervalo permitido: entre 1 y 365 días calendario.
- Valores fuera del rango deben rechazarse.

### 3.3 Cambios de frecuencia tras formalización

1. Requiere autorización del prestamista.
2. Las cuotas pagadas no se modifican.
3. Los vencimientos históricos se conservan.
4. Se genera una nueva versión del cronograma.
5. Se conserva el cronograma anterior.
6. Se registra el motivo del cambio.
7. Las cuotas futuras pendientes se recalculan conforme a la nueva configuración aprobada.

El sistema debe identificar claramente cuál es el cronograma vigente.

### 3.4 Determinismo

- Fechas generadas de forma determinista desde fecha de referencia.
- Evitar desplazamientos acumulativos.

## 4. Calendario de días no cobrables (P-05 / P-05-S1 APROBADAS)

- Calendario configurable por prestamista.
- Contempla: días habilitados, fines de semana, feriados nacionales/locales, excepciones.
- **Regla:** cuando una cuota vence en día no habilitado, su vencimiento se traslada al siguiente día habilitado.
- Se conserva: fecha original de vencimiento, fecha ajustada, motivo del ajuste.
- La fecha contractual original no se sobrescribe.

### 4.1 Fuente y administración de feriados (P-05-S1)

- Calendario de referencia basado en feriados oficiales de Bolivia.
- Feriados nacionales: catálogo basado en publicaciones oficiales de autoridades competentes.
- Feriados departamentales/locales: configuración manual.
- Días excepcionales: el prestamista puede habilitar o deshabilitar fechas.
- Cada registro conserva: fecha, descripción, tipo, ámbito geográfico, usuario responsable.
- No se requiere API externa para generar cronogramas.
- Cambiar el calendario no modifica automáticamente préstamos formalizados.

## 5. Abonos parciales y distribución proporcional (P-01 / P-01-S1 APROBADAS)

### 5.1 Reglas base

- El abono reduce el saldo pendiente de la cuota seleccionada.
- La cuota pasa a `PARCIAL` si todavía conserva saldo.
- Cuando el saldo llega a cero por pagos, pasa a `PAGADA`.
- El pago original debe conservarse en el historial.
- No modificar el importe original de la cuota.
- El motor financiero no recalcula automáticamente el interés contractual por abono parcial.

### 5.2 Distribución proporcional (P-01)

- Se distribuye proporcionalmente entre capital e interés pendientes de la cuota seleccionada.
- Nuevos abonos se calculan sobre componentes pendientes, no sobre importes originales.

Ejemplo aprobado:
- Cuota: Bs 100 (capital 80, interés 20). Abono: Bs 50.
- Capital abonado: Bs 40; Interés abonado: Bs 10; Saldo restante: Bs 50.

### 5.3 Centavos residuales y determinismo (P-01-S1)

1. Calcular proporción sobre saldos pendientes de capital e interés de la cuota.
2. Redondear el primer componente a dos decimales.
3. Calcular el segundo componente como diferencia respecto al importe distribuible, evitando pérdida de centavos.
4. No aplicar a ningún componente más de su saldo pendiente.
5. Si un componente alcanza su límite, asignar el residuo al otro componente cuando tenga saldo disponible.
6. No permitir asignaciones superiores al importe efectivamente recibido ni al saldo pendiente de la cuota.

### 5.4 Pruebas límite obligatorias (P-01-S1)

- Abono de Bs 0,01.
- Abono inferior al saldo de capital.
- Abono inferior al saldo de interés.
- Pago exacto del saldo pendiente.
- Importe recibido superior al saldo de la cuota.
- Componentes con valores muy pequeños.
- Varios abonos parciales consecutivos.
- Comprobación de que no se pierden ni duplican centavos.
- Comprobación de idempotencia y consistencia de las operaciones.

## 6. Excedentes y saldo a favor (P-02 / P-02-S1 / P-02-S2 APROBADAS)

### 6.1 Confirmación de excedentes (P-02, P-02-S1)

- Cuando el importe recibido supera el saldo de la cuota seleccionada, el excedente **no se aplica silenciosamente**.
- El cobrador puede confirmar la aplicación del excedente siempre que exista **instrucción expresa del prestatario**.
- Flujo:
  1. Cobrador registra importe efectivamente recibido.
  2. Sistema detecta excedente.
  3. Presenta opciones: aplicar a cuotas siguientes en orden cronológico, o mantener como saldo a favor.
  4. Cobrador registra la elección expresada por el prestatario.
  5. Sistema registra quién confirmó, cuándo, qué opción eligió y qué operación se ejecutó.
- El prestamista también puede realizar esta operación.
- El cobrador no puede decidir unilateralmente la aplicación del excedente.
- Si no existe confirmación, el excedente permanece como saldo a favor sin aplicación automática.
- Sin distribución automática en MVP inicial.

### 6.2 Modelo de saldo a favor (P-02-S2)

Entidades conceptuales:
- **BorrowerCreditBalance:** id, organización, prestatario, moneda, saldo disponible (calculado por movimientos).
- **BorrowerCreditTransaction:** id, saldo a favor relacionado, tipo movimiento, importe, referencia pago original, referencia aplicación, usuario responsable, fecha, motivo.

Reglas:
1. Saldos a favor no expiran automáticamente.
2. No se consumen sin confirmación.
3. Se pueden aplicar a cuotas futuras del mismo prestatario y misma organización.
4. Cada consumo genera movimiento independiente.
5. Saldo disponible se obtiene de movimientos registrados.
6. No usar saldo a favor entre organizaciones distintas.
7. Devolución de saldo a favor en efectivo fuera del MVP.

## 7. Condonaciones (P-03 / P-03-S1 APROBADAS)

### 7.1 Alcance y permisos

- Condonación parcial/total de capital, interés o ambos.
- Prestamista: autoriza y ejecuta.
- Cobrador: puede solicitar, no aprobar.
- Prestatario: no puede condonar.
- Admin plataforma: no autorización automática para modificar deudas de prestamista.

### 7.2 Reglas

1. Motivo obligatorio.
2. Registro de usuario que realiza la operación.
3. Fecha, importe, concepto y préstamo/cuota afectados.
4. Importe original contractual permanece preservado.
5. Condonación se registra como movimiento independiente, no como pago.

### 7.3 Estados tras condonación (P-03-S1)

Estados de cuota:

| Estado | Significado |
|---|---|
| `PENDIENTE` | Sin pagos ni condonaciones aplicadas |
| `PARCIAL` | Existe saldo pendiente y se recibió un pago |
| `PAGADA` | Se cubrió completamente mediante pagos |
| `VENCIDA` | Tiene saldo pendiente y venció |
| `LIQUIDADA_POR_CONDONACION` | Su saldo llegó a cero mediante condonación |

- Si una cuota llega a cero mediante combinación de pagos y condonaciones, se clasifica como `LIQUIDADA_POR_CONDONACION`.

Estados de préstamo:

| Estado | Significado |
|---|---|
| `ACTIVO` | Mantiene cuotas pendientes |
| `ATRASADO` | Tiene cuotas vencidas con saldo pendiente |
| `CERRADO` | No mantiene deuda pendiente |
| `CANCELADO` | Reservado para cancelaciones administrativas o contractuales |

- La condonación total debe quedar identificada como motivo de cierre cuando corresponda.
- Reportes financieros deben diferenciar dinero efectivamente recaudado de deuda condonada.

## 8. Reversiones (P-04 / P-04-S1 APROBADAS)

### 8.1 Permisos y reglas base

- Se permiten reversiones parciales y totales.
- Prestamista: puede solicitar, autorizar y ejecutar.
- Cobrador: puede solicitar.
- Prestatario: no puede revertir pagos.
- Admin plataforma: no interviene automáticamente en operaciones financieras privadas.

Reglas:
1. Motivo obligatorio.
2. Registro de quién solicita y quién autoriza.
3. No se elimina físicamente el pago original.
4. No se puede revertir más importe del que permanece disponible para reversión.
5. Se conserva historial de pagos, asignaciones y reversiones.
6. Saldos afectados se actualizan transaccionalmente.
7. No se establece ventana temporal arbitraria.

### 8.2 Reversión de allocations (P-04-S1)

- Se revierte exactamente las asignaciones originales de un pago, sin redistribuir automáticamente otros pagos.
- Las asignaciones originales no se eliminan.
- La reversión genera movimientos inversos vinculados a las allocations originales.
- La reversión parcial identifica exactamente qué parte del pago se revierte.
- No se puede revertir más importe del que permanece vigente.
- No se redistribuyen automáticamente pagos posteriores.
- Los estados de cuotas se recalculan considerando pagos, reversiones y condonaciones vigentes.
- Si existen operaciones posteriores dependientes, el sistema advierte la situación y exige revisión antes de autorizar la reversión.

## 9. Auditoría

- Todo evento crítico genera `AuditEvent` append-only.
- Campos mínimos: actor, rol/contexto, lender, acción, entidad, id, antes/después, motivo, timestamp UTC.
- Pagos, allocations, reversiones, condonaciones, saldos a favor y versiones de cronograma con referencia cruzada.
- No registrar secretos.

## 10. Validación legal

Todas las tasas, intereses, condiciones, divulgaciones y tratamiento de datos deben contemplar la normativa boliviana aplicable y quedan sujetas a revisión legal antes de producción.