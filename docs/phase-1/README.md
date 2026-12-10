# Fase 1 — Análisis y arquitectura

## Objetivo

Definir el alcance real del MVP, la arquitectura modular, el modelo conceptual de datos, roles/permisos, flujos operativos, reglas del motor financiero y riesgos, antes de implementar código.

## Estado

- **Fase:** 1 — Análisis y arquitectura.
- **Estado:** Documentación actualizada con subdecisiones P-01-S1 a P-08-S1 aprobadas.
- **Implementación:** No iniciada. Esta fase no crea código de aplicación, infraestructura, migraciones ni dependencias.

## Entregables

| Entregable | Archivo | Estado |
|---|---|---|
| Requisitos y alcance MVP | [requirements.md](requirements.md) | Actualizado |
| Reglas de negocio y financieras | [business-rules.md](business-rules.md) | Actualizado |
| Arquitectura | [architecture.md](architecture.md) | Actualizado |
| Modelo de datos conceptual | [data-model.md](data-model.md) | Actualizado |
| Flujos | [flows.md](flows.md) | Actualizado |
| Matriz RBAC | [rbac-matrix.md](rbac-matrix.md) | Actualizado |
| Riesgos | [risks.md](risks.md) | Actualizado |
| Roadmap | [roadmap.md](roadmap.md) | Actualizado |
| ADR inicial | [adrs/0001-initial-decisions.md](adrs/0001-initial-decisions.md) | Actualizado |
| Preguntas abiertas / especificaciones pendientes | [open-questions.md](open-questions.md) | Actualizado |

## Decisiones aprobadas

- **P-01 a P-08:** aprobadas a nivel de política funcional.
- **P-01-S1 a P-08-S1:** aprobadas como subdecisiones de especificación funcional/técnica documental.
- No se registraron observaciones adicionales del propietario.

## Trabajos técnicos derivados antes de implementar (no son nuevas decisiones de negocio)

- Traducir reglas a invariantes del modelo de datos.
- Definir transacciones y restricciones de integridad.
- Completar matriz RBAC con todos los endpoints definitivos.
- Definir estados y eventos en el modelo de dominio.
- Especificar casos de prueba y resultados esperados.
- Diseñar versionado de cronogramas y operaciones auditables.
- Definir procedimiento operativo de respaldos y restauración.

## Gate de salida de Fase 1

La Fase 1 se considera lista para avanzar a Fase 2 cuando:

1. El propietario valida este paquete documental actualizado.
2. Se aceptan los trabajos técnicos derivados como insumo de implementación.
3. Se autoriza explícitamente la Fase 2 (infraestructura base).