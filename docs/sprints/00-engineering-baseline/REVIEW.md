# Sprint 00 — Review
Estado: ACEPTADO por el usuario. Fecha: 2026-12-22.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A00-01 | `uv sync --locked --group dev` y `npm ci` en directorios limpios: exit 0. Python 3.12.10, Node 24.21.0. Ver excepción de prerelease. | PASS con excepción |
| A00-02 | PostgreSQL 17.12 healthy, `pg_isready` correcto, Alembic `0001 (head)`. `/ready` 200 con DB, 503 con DB detenida y 200 al recuperarla. Upgrade/downgrade/upgrade correcto en DB temporal. | PASS |
| A00-03 | `/health` 200 directo y por proxy Vite. pytest 2/2, Vitest 1/1, typecheck y build exit 0. [Captura](evidence/ui-api-available.png). | PASS |
| A00-04 | `.env` ignorado por Git; API-Football deshabilitada y sin clave por defecto; PostgreSQL, API y Vite en 127.0.0.1. `.env.example` pendiente de revisión por el usuario. | PASS parcial |

## Entorno
Windows 11; Intel Core Ultra 7 265H, 16 procesadores lógicos; 63 GB RAM; 149 GB libres en C. Docker 29.8.0 (unos 4 GB asignados), Compose 5.5.1, uv 0.12.19, npm 11.19.0.

## Versiones principales
FastAPI 0.168.4, SQLAlchemy 2.0.59, Alembic 1.20.1, Psycopg 3.3.10, Pydantic 2.14.4, React 19.3.1, Vite 8.4.5, TypeScript 5.9.3, Vitest 4.1.12.

## Implementación y cambios
- `uv.lock` y `apps/web/package-lock.json` generados.
- Ruff: `src` declara las raíces de código propio; corrige I001 en `tests/unit/test_health.py` sin modificar el test.
- `.gitattributes` fija LF para que los scripts Bash funcionen tras clonar en Windows.
- PostgreSQL local en el puerto 5433, porque otro proyecto del equipo usa 5432. Configurado en `.env`, no versionado.
- [ADR 009](../../adr/009-pilot-scope-free-quota.md): competiciones iniciales y uso exclusivamente gratuito.

## Pruebas omitidas y observaciones
- Prerelease `opentelemetry-semantic-conventions 0.67b2`: transitiva de MLflow, sólo en el grupo `ml`; no se instala en S00. Reevaluar en S06.
- pytest advierte que `httpx` con `starlette.testclient` está deprecado; no bloquea.
- No se ejecutó el workflow de GitHub Actions ni se verificó manualmente el cambio de tema claro/oscuro.
- `mypy` pasa en `src/config` y `src/application`, pero no forma parte de `check.sh`.

## Riesgos, deuda y acciones
ADR 001–008 aceptados. Con unos 4 GB asignados a Docker, revisar memoria antes de cargas grandes.

## Aceptación
Aceptado por el usuario el 2026-12-22. El inicio de Sprint 01 requiere autorización aparte.
