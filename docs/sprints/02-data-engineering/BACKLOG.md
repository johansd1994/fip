# Sprint 02 — Backlog
Avance en [REVIEW](REVIEW.md). Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T02-01 | Diseñar ERD físico y migraciones Alembic (FK, uniqueness, indexes). | S01 | M | IN REVIEW: migraciones 0004 a 0006; gold, ml y graph se crean cuando se usen |
| T02-02 | Normalizar reference/season/team/player/fixture, events/lineups/injuries/stats. | T02-01 | L | IN REVIEW: calendarios, jugadores, lesiones y detalle |
| T02-03 | Implementar mapping entre fuentes: reglas candidatas, review manual y versionado; no match automático incierto. | T02-02 | L | TRASLADADA a T10-00: las temporadas completas de ambas fuentes no coinciden. Dentro de una fuente, hecho |
| T02-04 | Crear ETL incremental y DQ rules; idempotencia, corrections, resume/cursor. | T02-02 | L | IN REVIEW: checkpoint por payload, correcciones y regreso a contenido anterior |
| T02-05 | Probar PostgreSQL aislado con replay twice, rollback y conteos; actualizar diccionario y lineage. | T02-04 | M | IN REVIEW |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
