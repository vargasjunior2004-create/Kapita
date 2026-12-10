# Fase 2 — Infraestructura base

## Objetivo

Preparar la base técnica del repositorio para desarrollo local reproducible, sin implementar lógica de negocio.

## Estado

- **Fase:** 2 — Infraestructura base
- **Estado:** Completada y validada por el propietario
- **Autorización:** otorgada por el usuario en conversación ("implmentar fase 2")

## Alcance implementado

- Estructura base de repositorio (`backend/`, `frontend/`, `docs/`).
- Backend FastAPI esqueleto con endpoint de salud `GET /api/v1/health`.
- Configuración por variables de entorno con `pydantic-settings`.
- Frontend React + TypeScript + Vite + Tailwind CSS esqueleto.
- Pruebas base: `pytest` para backend, `vitest` + Testing Library para frontend.
- Calidad base: `ruff` y `mypy` en backend; `eslint` y `tsc` en frontend.
- Dockerfiles para backend y frontend, y `docker-compose.yml` con PostgreSQL, backend y frontend.
- Archivos `.env.example` en raíz, backend y frontend.
- `.gitignore` y `.dockerignore`.

## Fuera de alcance (no implementado)

- Lógica de negocio financiera.
- Modelos SQLAlchemy/Alembic de dominio.
- Autenticación, RBAC, endpoints de negocio.
- Migraciones de dominio (Fase 3).
- Integración real con Supabase gestionado (se usa PostgreSQL local en Docker para desarrollo).

## Estructura creada

```text
.
├── .env.example
├── .gitignore
├── README.md
├── docker-compose.yml
├── backend/
│   ├── .dockerignore
│   ├── .env.example
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       └── router.py
│   │   └── core/
│   │       ├── __init__.py
│   │       └── config.py
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       └── test_health.py
├── frontend/
│   ├── .dockerignore
│   ├── .env.example
│   ├── Dockerfile
│   ├── eslint.config.js
│   ├── index.html
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── tsconfig.app.json
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   ├── vite.config.ts
│   └── src/
│       ├── App.test.tsx
│       ├── App.tsx
│       ├── index.css
│       ├── main.tsx
│       ├── vite-env.d.ts
│       └── test/
│           └── setup.ts
└── docs/
    ├── phase-1/
    └── phase-2/
        └── README.md
```

## Ejecución local

### Con Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

Servicios:
- Frontend: http://localhost:5173
- Backend: http://localhost:8000
- Health: http://localhost:8000/api/v1/health
- PostgreSQL: localhost:5432

### Backend local (sin Docker)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload
```

Pruebas/calidad backend:

```bash
cd backend
pytest
ruff check .
mypy app
```

Las pruebas de integración requieren un servidor PostgreSQL **exclusivo para pruebas** y un usuario con permiso `CREATEDB`. Crean una base temporal `kapita_test_<identificador>` por ejecución y la eliminan al terminar; no usan ni eliminan la base indicada en `TEST_DATABASE_URL`. Si la ejecución se interrumpe bruscamente, puede quedar una base temporal que debe identificarse antes de limpiarla. Si PostgreSQL no está disponible, las pruebas de integración se omiten: revisar el resumen de `pytest`.

### Frontend local (sin Docker)

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Pruebas/calidad frontend:

```bash
cd frontend
npm run test
npm run lint
npm run build
```

## Decisiones técnicas de Fase 2

- **PostgreSQL local en Docker:** Supabase se mantiene como PostgreSQL gestionado objetivo (P-07/P-07-S1), pero el entorno local usa contenedor PostgreSQL para reproducibilidad.
- **Configuración por entorno:** credenciales/URLs por variables de entorno; `.env.example` sin secretos reales.
- **Esqueleto mínimo:** solo health endpoint y UI base; sin reglas financieras ni dominio implementado.
- **Calidad desde inicio:** lint, type checking y tests base configurados antes de lógica de negocio.
- **Alembic/SQLAlchemy declarados:** dependencias incluidas por stack definido; implementación de modelos y migraciones queda para Fase 3.

## Criterio de salida Fase 2

El gate se considera cumplido cuando el propietario valida que el stack base ejecuta localmente y autoriza Fase 3. En este entorno no se ejecutó Docker Compose completo durante la implementación; se recomienda validación local con los comandos indicados.
