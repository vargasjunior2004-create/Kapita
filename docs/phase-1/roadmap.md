# Roadmap — MVP AppCredito

## 1. Enfoque

Desarrollo por fases, incremental, con autorización explícita para avanzar. Cada fase entrega objetivo, análisis, archivos, implementación autorizada, pruebas, documentación y pendientes.

## 2. Fases

| Fase | Nombre | Objetivo | Entregables clave | Gate de salida |
|---|---|---|---|---|
| 1 | Análisis y arquitectura | Cerrar alcance, reglas, modelo y decisiones. | Docs Fase 1, P-01-P-08 y P-01-S1-P-08-S1 aprobadas. | Validación propietario + autorización Fase 2. |
| 2 | Infraestructura base | Estructura repo, Docker, calidad, entornos. | Backend/frontend skeleton, Docker Compose, lint/test, envs. | Stack base ejecuta local. |
| 3 | Base de datos y migraciones | Modelo físico y migraciones. | SQLAlchemy 2, Alembic, constraints, índices, seeds. | Migraciones aplican limpio. |
| 4 | Autenticación y RBAC | Identidad, sesiones, roles, aislamiento. | Auth FastAPI, RBAC, ownership checks, tests. | Matriz RBAC implementada y probada. |
| 5 | Prestatarios y portal base | Gestión prestatarios y acceso portal. | CRUD prestatarios, cuenta portal, aislamiento. | Acceso por rol validado. |
| 6 | Motor financiero y préstamos | FLAT_TOTAL_TERM, cronograma, formalización, versionado. | Motor puro, tests canónicos, cronogramas, snapshot. | Ejemplo canónico y casos límite pasan. |
| 7 | Pagos, abonos, reversiones, condonaciones | Flujo financiero completo MVP. | Pagos, allocations, excedentes, saldo a favor, reversiones, condonaciones, auditoría. | Invariantes financieras probadas. |
| 8 | Cobranzas y asignaciones | Operación de cobrador. | Asignación por préstamo, cola día/vencidas, permisos. | Cobrador opera solo asignados. |
| 9 | Interfaz operativa | Hacer utilizables los flujos existentes por rol. | Autenticación UI, gestión de prestatarios/préstamos, pagos, asignaciones y cola de cobranzas conectados a FastAPI. | Flujos clave probados por rol en React. |
| 10 | Dashboard y reportes | Visibilidad operativa. | Saldo pendiente, vencidas, vence hoy, recaudado neto y condonado separado; cortes `America/La_Paz`. | Métricas y alcance por rol validados. |
| 11 | Endurecimiento y despliegue | Calidad, seguridad, Render. | Hardening, pruebas, backups/restauración, docs deploy. | Revisión final y despliegue autorizado. |

## 3. Dependencias críticas

- Fase 2 depende de validación de Fase 1.
- Fase 3 depende de invariantes de modelo y decisiones P-01-S1..P-08-S1.
- Fase 4 depende de P-06-S1 y P-07-S1.
- Fase 6 depende de P-01-S1, P-05-S1, P-08-S1.
- Fase 7 depende de P-02-S1/S2, P-03-S1, P-04-S1.
- Despliegue depende de revisión legal y checklist de seguridad/respaldos.

## 4. Trabajos técnicos derivados (previos a implementación)

- Traducir reglas a invariantes del modelo de datos.
- Definir transacciones y restricciones de integridad.
- Completar matriz RBAC con todos los endpoints definitivos.
- Definir estados y eventos en el modelo de dominio.
- Especificar casos de prueba y resultados esperados.
- Diseñar versionado de cronogramas y operaciones auditables.
- Definir procedimiento operativo de respaldos y restauración.

## 5. Criterios transversales

- Sin código fuera de fase autorizada.
- Tests automatizados para lógica crítica.
- Documentación actualizada.
- Sin `FLOAT` para dinero.
- Sin eliminación física de pagos.
- Auditoría en operaciones críticas.
- Revisión de aislamiento por tenant.