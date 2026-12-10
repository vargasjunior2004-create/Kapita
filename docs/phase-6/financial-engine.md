# Motor financiero `FLAT_TOTAL_TERM`

## 1. Definición

- El interés se calcula una sola vez sobre el capital inicial.
- `total_rate_percent` es el porcentaje total del préstamo, no una tasa mensual ni diaria.
- Fórmulas:
  - `interés_total = redondear(capital × tasa_total / 100, 2)`
  - `total_a_devolver = capital + interés_total`
  - `cuota_base = redondear(total_a_devolver / plazo, 2)`
  - `cuota_final = total_a_devolver - cuota_base × (plazo - 1)`

## 2. Redondeo determinista

- Todos los importes usan `Decimal`, nunca `float`.
- Persistencia y respuestas usan `NUMERIC(14,2)` / dos decimales.
- Redondeo monetario: `ROUND_HALF_UP`.
- Las primeras `plazo - 1` cuotas usan la cuota base redondeada; la última absorbe la diferencia.
- Si el redondeo hacia arriba produjera una última cuota negativa en préstamos de importes muy pequeños, la cuota base cae al piso y la última conserva el remanente. Nunca se genera una cuota negativa.
- El total a devolver debe ser al menos un centavo por cuota; de lo contrario se rechaza el préstamo.

### 2.1 Ejemplo canónico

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

## 3. Desglose capital / interés

- El interés total se reparte proporcionalmente al total de cada cuota usando centavos enteros.
- Los centavos residuales se asignan desde la última cuota hacia atrás, de forma determinista.
- El capital de cada cuota es `total_cuota - interés_cuota`.
- Invariantes comprobadas:
  - `suma(capital_cuotas) = capital`
  - `suma(interés_cuotas) = interés_total`
  - `suma(total_cuotas) = total_a_devolver`
  - `total_cuota = capital_cuota + interés_cuota`
  - Ningún componente es negativo.

## 4. Fechas de vencimiento

La cuota `n` se calcula desde `start_date` con la frecuencia elegida:

| Frecuencia | Regla | Primera cuota |
|---|---|---|
| Diaria | Cada 1 día calendario | `start_date + 1 día` |
| Semanal | Cada 7 días | `start_date + 7 días` |
| Quincenal | Cada 15 días | `start_date + 15 días` |
| Mensual | Mismo día ancla de cada mes, ajustado al último día del mes | `start_date + 1 mes` |
| Personalizada | Cada `interval_days` (1-365) | `start_date + interval_days` |

- La fecha ancla mensual se toma del día de `start_date` y no se reemplaza por la fecha ajustada.
- Ejemplo con inicio 31/01/2026: 28/02/2026, 31/03/2026, 30/04/2026, 31/05/2026.
- El cálculo es determinista y no acumula desplazamientos.

## 5. Calendario y días no habilitados

- Por defecto todos los días están habilitados.
- Una `CalendarException` con acción `INHABILITAR` deshabilita la fecha.
- Una `CalendarException` con acción `HABILITAR` vuelve a habilitar la fecha.
- Las reglas del prestamista tienen prioridad sobre las reglas globales.
- Si un vencimiento cae en día no habilitado, se traslada al siguiente día habilitado.
- Se conserva:
  - `scheduled_due_date`: fecha contractual original.
  - `adjusted_due_date`: fecha efectiva.
  - `adjustment_reason`: motivo cuando hubo traslado.
- Cambiar el calendario no modifica cronogramas ya formalizados; solo afecta cronogramas generados después.

## 6. Formalización y versionado

- `POST /api/v1/loans` formaliza el préstamo de inmediato, guarda el snapshot inmutable y crea la versión 1 del cronograma.
- No existen préstamos en borrador en esta fase.
- `LoanOriginalTerms` conserva capital, tasa, interés, total, plazo, frecuencia, fechas y referencia a la versión.
- `POST /api/v1/loans/{id}/frequency-change`:
  - exige motivo y autorización del propietario;
  - marca la versión vigente como `HISTORICO`;
  - crea una nueva versión `VIGENTE`;
  - conserva las cuotas de la versión anterior;
  - recalcula las fechas desde la fecha de inicio original;
  - mantiene capital, tasa, interés, total y plazo.
- En esta fase se rechaza la reprogramación si alguna cuota tiene pagos o condonaciones, porque ese flujo se implementa en Fase 7. Cuando exista, la nueva versión deberá preservar las cuotas ya pagadas y recalcular únicamente las pendientes.

## 7. Estados en esta fase

- Préstamo formalizado: `ACTIVO`.
- Cuotas: `PENDIENTE`.
- `ATRASADO`, `VENCIDA`, `PAGADA`, `PARCIAL`, `CERRADO` y `LIQUIDADA_POR_CONDONACION` se actualizarán con pagos, condonaciones y cobranzas en las fases 7 y 8.
- No se implementa mora automática ni penalidades.

## 8. Validaciones

| Regla | Valor |
|---|---|
| Capital | Mayor que cero, `NUMERIC(14,2)` |
| Tasa total | Mayor o igual a cero, `NUMERIC(7,4)` |
| Total a devolver | No puede exceder `999.999.999.999,99` (`NUMERIC(14,2)`) |
| Plazo | 1 a 1.000 cuotas |
| Frecuencia personalizada | 1 a 365 días |
| Configuración de frecuencia | Solo `CUSTOM` admite `interval_days` |
| Total por cuota | Al menos Bs 0,01 |
| Prestatario | Debe existir, pertenecer al tenant y estar activo |

## 9. Vectores de prueba

- `1000,00 / 15% / 24` → interés `150,00`; 23 × `47,92` + `47,84`.
- `500,00 / 0% / 3` → `166,67`, `166,67`, `166,66`.
- `100,00 / 10% / 3` → `36,67`, `36,67`, `36,66`.
- `15,00 / 0% / 1000` → la última cuota absorbe el remanente sin importes negativos.
- Inicio `31/01/2026`, frecuencia mensual → 28/02, 31/03, 30/04, 31/05, 30/06.
- Fecha deshabilitada → se conserva la original y se traslada la ajustada.
