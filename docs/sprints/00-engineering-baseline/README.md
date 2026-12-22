# Sprint 00 — Engineering Baseline

Estado: planificado, no aceptado.
## Objetivo
Validar el scaffold y obtener un entorno local reproducible.
## Dependencias
Ninguna. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Entorno Windows/Git Bash, Git local, locks, PostgreSQL, FastAPI, React, calidad, documentación. Sin API calls ni modelos.
## Entregables
Lockfiles reales, reporte de entorno, salida checks, screenshot y ADR aceptados.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A00-01 | Versiones y locks reproducibles | Instalar clean desde lock; confirmar Python 3.12, Node compatible y sin prereleases. |
| A00-02 | Postgres y Alembic 0001 funcionales | compose up, pg_isready, alembic current; probar /ready 200 y 503 con DB detenida (DB de prueba). |
| A00-03 | Backend y frontend compilan y tests pasan | curl health, prueba unit, npm test/build/typecheck, capturas de UI. |
| A00-04 | No secretos, ni fuentes habilitadas por defecto | Revisar git status/ignore, config, bind localhost y documentación. |

## Riesgos y mitigación
Docker/WSL o puertos ocupados; red/dependencias inaccesibles. Bloquear si entorno no validado.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
