# Sprint 08 — Backlog
Las entregas siguen el [diseño](DESIGN.md#entregas). Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T08-01 | Configurar design tokens, layout/sidebar/theme/router/filters y typed client. | S07 | M | Hecho (entrega 1), pendiente de revisión |
| T08-02 | Implementar dashboard/fixtures/predictions (H/D/A, heatmap y metadata). | T08-01 | L | Hecho (entregas 1 y 2), pendiente de revisión |
| T08-03 | Implementar Team y Player trends/sample/unknown injury, Model Lab y Data Center. | T08-02 | L | Parcial: equipos y jugadores (entrega 3); Model Lab y Data Center pendientes |
| T08-04 | Implementar estados loading/error/empty/stale, keyboard, responsive y tablas alternativas. | T08-03 | L | Parcial: estados, teclado y tamaños del inicio, partido, equipos y jugadores (entregas 1 a 3) |
| T08-05 | Pruebas frontend/e2e con API local fixtures; screenshots 360/768/1440 + modo claro/oscuro. | T08-04 | M | TODO |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
