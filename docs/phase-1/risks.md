# Riesgos — Fase 1

## 1. Riesgos técnicos

| Riesgo | Impacto | Mitigación | Estado |
|---|---|---|---|
| Errores de redondeo/proporcionalidad en P-01-S1 | Diferencias de centavos, saldos inconsistentes | `Decimal` + `NUMERIC(14,2)`, reglas deterministas, pruebas límite obligatorias. | Mitigado por diseño; validar en implementación |
| Concurrencia en pagos/reversiones/saldo a favor | Doble aplicación, saldo negativo | Transacciones, locks apropiados, idempotencia, movimientos derivados. | Abierto |
| Complejidad de versionado de cronograma P-08-S1 | Cronograma vigente incorrecto, cuotas mal recalculadas | Versionado explícito, no modificar pagadas, auditoría, tests. | Abierto |
| Reversiones con operaciones dependientes P-04-S1 | Inconsistencia en estados | Advertir y exigir revisión antes de autorizar; recalcular estados. | Mitigado por diseño |
| Complejidad calendario configurable P-05-S1 | Vencimientos incorrectos | Generador determinista, conservar fecha original, pruebas por frecuencia/feriado. | Abierto |
| RLS mal configurada o tomada como sustituto de auth | Fuga de datos o falsa seguridad | RLS defensa adicional; FastAPI autorización principal; pruebas cross-org. | Abierto |
| Dependencia de Render free tier | Cold starts, límites recursos | Documentar límites, optimizar arranque, plan de escalado. | Abierto |

## 2. Riesgos financieros

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Fórmula FLAT mal implementada | Cobros incorrectos | Ejemplo canónico como test obligatorio. |
| Excedentes mal asignados | Saldos incorrectos, reclamos | Confirmación explícita, registro quién/cuándo/opción, sin auto-distribución. |
| Saldo a favor inconsistente | Pérdida de trazabilidad | Entidad independiente + movimientos; saldo derivado; no consumo sin confirmación. |
| Reversiones mal aplicadas | Inconsistencia financiera | Movimientos inversos por allocation original; no redistribuir pagos posteriores. |
| Condonaciones sin control | Pérdida financiera/fraude | Solo prestamista autoriza/ejecuta; motivo; auditoría. |
| Edición de préstamo formalizado | Alteración contractual | Snapshot inmutable, versionado de cronograma, auditoría. |

## 3. Riesgos legales/compliance (Bolivia)

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Tasas/condiciones no conformes a normativa boliviana | Sanciones, nulidad, reclamos | Revisión legal antes de producción; no hardcodear supuestos regulatorios. |
| Tratamiento de datos personales sin base adecuada | Riesgo legal/reputacional | Minimización de datos, controles de acceso, revisión legal de privacidad. |
| Contratos/divulgaciones insuficientes | Conflictos con prestatarios | Validar textos/flujo contractual con asesoría legal. |
| Evidencia insuficiente en condonaciones/reversiones | Disputas | Auditoría append-only con motivo, usuario, fecha, importe, referencias. |

## 4. Riesgos de seguridad

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Fuga de datos entre prestamistas | Crítico | `lender_id` obligatorio, RBAC server-side, tests cross-org. |
| Escalación de privilegios | Crítico | RBAC + propiedad de recurso + asignación; matriz técnica por endpoint. |
| Cobrador accede fuera de asignación | Alto | Validar `CollectorAssignment` activa en backend. |
| Cobrador confirma excedente sin instrucción | Alto | Registrar instrucción expresa del prestatario; auditoría; regla P-02-S1. |
| Admin plataforma accede a datos privados | Alto | Sin acceso automático; soporte excepcional solo política explícita auditada. |
| Hashing débil de contraseñas | Alto | Argon2id/equivalente; nunca sha1/md5. |
| Secretos en código/Git | Alto | Variables de entorno/gestor de secretos; rotación; separación dev/prod. |
| CSRF/XSS/inyección | Alto | Defensas estándar FastAPI/React, validación, headers, ORM parametrizado. |

## 5. Riesgos derivados de AtomCredit (referencia)

AtomCredit se analizó solo como referencia. Patrones a **no copiar**: licencia no explícita, RBAC no enforced, endpoint pagos sin auth en front controller, hashing débil, credenciales hardcodeadas, pagos sin transacción/reversión/excedente robusto, auditoría no funcional, eliminación física. **Acción:** referencia conceptual únicamente.