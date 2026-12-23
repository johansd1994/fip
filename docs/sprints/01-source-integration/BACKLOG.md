# Sprint 01 — Backlog
Avance en [REVIEW](REVIEW.md). Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T01-01 | Revisar términos y registrar autorización; no persistir contenido sin permiso; definir allowlist piloto. | S00 | M | DONE: términos revisados; cohorte en ADR 009 |
| T01-02 | Crear interfaz provider, cliente v3 con key server-side, control presupuesto/headers/timeouts/retries. | T01-01 | L | DONE: verificado con datos sintéticos y llamadas reales |
| T01-03 | Implementar manifest StatsBomb a commit fijo y parser de competitions/matches/events/lineups por fixture sintético. | T01-02 | L | DONE: verificado con datos sintéticos y un partido real |
| T01-04 | Ejecutar discovery autorizado y muestra mínima; medir cobertura y nulls, injuries availability y timestamps. | T01-03 | L | DONE: calendarios, lesiones y muestra de detalle medidos; comando de ingesta publicado; latencia en vivo y prepartido trasladada a S09 |
| T01-05 | Reportar coverage/provenance y aprobar cohorte; preparar tests de 429/200 errors y paginated. | T01-04 | M | DONE: informe aceptado por el usuario |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
