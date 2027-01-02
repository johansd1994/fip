# Sprint 09 — Backlog
Estado: diseño aprobado el 2026-12-27; entrega 2 implementada, pendiente de aceptación; entrega 1 (medición real) sin autorizar. Las entregas siguen el [diseño](DESIGN.md#entregas). Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T09-01 | Implementar worker + scheduler lock/lease y presupuesto diario por watchlist. | S01,S07,S08 | M | Implementada (entrega 2); sin uso real |
| T09-02 | Ingesta incremental events/stats/pregame injuries según cobertura y correcciones VAR. | T09-01 | L | Parcial: estado en vivo, marcador corregido y rojas; faltan cronología de eventos, estadísticas y lesiones |
| T09-03 | Crear estado live as-of y baseline intensidades restantes; guardar versiones y fallback. | T09-02 | L | Parcial: modelo validado (T3a) y cálculo en el worker (T3b); pendiente de aceptación y sin registrar en la base principal |
| T09-04 | Implementar WS y frontend invalidation reconnect/refetch; marcar stale y unavailable. | T09-03 | L | Implementada (API, WebSocket y pantalla); pendiente de aceptación, probada sólo con datos sintéticos |
| T09-05 | Replay sintético con red card, goal cancel, timeout y quota; prueba controlada sólo con autorización, benchmark backup/restore. | T09-04 | M | Parcial: repetición sintética; faltan prueba real y restauración |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
